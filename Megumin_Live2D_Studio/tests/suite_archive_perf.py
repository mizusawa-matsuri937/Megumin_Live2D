"""Isolated WAL archive tests. Run with --bench for append timings, no network."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import pathlib
import sqlite3
import statistics
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

if str(pathlib.Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
ltm = importlib.import_module("memory_consolidator")


@contextlib.contextmanager
def isolated(episodes=0):
    with tempfile.TemporaryDirectory(prefix="pet_archive_") as folder:
        path = pathlib.Path(folder)
        db = ltm.LongTermMemoryConsolidator(
            str(path / "test.sqlite3"), config_path=str(path / "unused.json"),
            env_path=str(path / "unused.env"), environ={"LLM_PROVIDER": "mock"},
            pool=object(), ltm_config={"enable_l1_micro_extract": False},
        )
        try:
            if episodes:
                with db._db_lock, db._tx(db._conn):
                    db._conn.executemany(
                        "INSERT INTO memory_episodic "
                        "(episode_id,event_date,topic,summary,keywords_json,norm_terms_json,created_at,updated_at) "
                        "VALUES (?,'2026-12-24',?,?,?,?,1,1)",
                        (episode(i) for i in range(episodes)),
                    )
                with db._db_lock:
                    db._rebuild_snapshot_locked()
            yield db
        finally:
            db.close()


def episode(i):
    topic = f"观星小组第{i}次记录"
    summary = f"一起用望远镜辨认夜空中星团的位置，写下观测笔记，第{i}页。"
    words = ["观星", "望远镜", "星团", f"记录{i}"]
    terms = ltm._extract_2grams(" ".join([topic, summary, *words]))
    return (f"e{i}", topic, summary, json.dumps(words), json.dumps(terms))


def append(db, i):
    return db.enqueue_turn_archive(i, "我们换个角度看看星团。", "想试试这台望远镜。", 1800000000 + i)


def bench():
    print(sys.version.split()[0], "SQLite", sqlite3.sqlite_version, ltm.__file__)
    for n in (0, 10, 300, 1000):
        with isolated(n) as db:
            times = []
            for i in range(53):
                start = time.perf_counter_ns()
                row = append(db, i)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                assert row["pending_turns"] == i + 1 and row["ok"]
                if i >= 3:
                    times.append(elapsed)
            print(f"episodes={n} n={len(times)} median_ms={statistics.median(times):.4f} "
                  f"p95_ms={statistics.quantiles(times, n=100, method='inclusive')[94]:.4f}",
                  flush=True)


class ArchiveSnapshotTests(unittest.TestCase):
    def assert_fresh(self, db):
        with db._db_lock:
            actual = db._snapshot
            db._rebuild_snapshot_locked()
            self.assertEqual(actual, db._snapshot)

    def test_committed_append_shares_both_indexes_and_preserves_recall(self):
        with isolated(50) as db:
            before = db._snapshot
            context = db.build_turn_memory_context("观星小组用望远镜看到的星团")
            self.assertIn("观星小组", context)
            with mock.patch.object(db, "_rebuild_snapshot_locked", wraps=db._rebuild_snapshot_locked) as rebuild:
                for i in range(1, 32):
                    row = append(db, i)
                    self.assertEqual(row["pending_turns"], i)
                    self.assertEqual(row["should_consolidate"], i >= 30)
                rebuild.assert_not_called()
            self.assertEqual(before.pending_turns, 0)
            self.assertIs(before.ep_body_bm25, db._snapshot.ep_body_bm25)
            self.assertIs(before.ep_kw_bm25, db._snapshot.ep_kw_bm25)
            self.assertEqual(db.build_turn_memory_context("观星小组用望远镜看到的星团"), context)
            self.assert_fresh(db)

    def test_external_connection_updates_rows_counts_and_epoch(self):
        with isolated(2) as db, contextlib.closing(sqlite3.connect(db.db_path)) as peer:
            append(db, 1)
            with peer:
                peer.execute("UPDATE memory_episodic SET topic='新标题' WHERE episode_id='e1'")
                peer.execute("UPDATE memory_turn_archive SET consolidated_run_id=7")
            self.assertEqual(append(db, 2)["pending_turns"], 1)
            self.assertEqual(db._snapshot.episodes_by_id["e1"]["topic"], "新标题")
            self.assertEqual(db._snapshot.max_consolidated_source_turn_index, 1)
            self.assert_fresh(db)
            old_epoch = db.get_memory_epoch()
            with peer:
                peer.execute("DELETE FROM memory_turn_archive")
                peer.execute("DELETE FROM memory_episodic")
                peer.execute("UPDATE memory_consolidation_state SET memory_epoch=memory_epoch+1")
            stale = db.enqueue_turn_archive(3, "旧轮次", expected_ltm_epoch=old_epoch)
            self.assertTrue(stale["aborted_epoch"])
            self.assertEqual(stale["pending_turns"], 0)
            self.assertEqual(db.get_memory_epoch(), old_epoch + 1)
            self.assertFalse(db._snapshot.episodes_by_id)
            self.assertEqual(append(db, 4)["pending_turns"], 1)
            self.assert_fresh(db)

    def test_same_connection_edits_and_trigger_side_effects(self):
        with isolated(2) as db:
            db._conn.execute("DELETE FROM memory_episodic WHERE episode_id='e1'")
            append(db, 1)
            self.assertNotIn("e1", db._snapshot.episodes_by_id)
            db._conn.execute(
                "CREATE TEMP TRIGGER edit_on_archive AFTER INSERT ON memory_turn_archive "
                "BEGIN UPDATE memory_episodic SET topic='标题更新'; END"
            )
            append(db, 2)
            self.assertEqual(db._snapshot.episodes_by_id["e0"]["topic"], "标题更新")
            self.assert_fresh(db)

    def test_rolled_back_snapshot_cannot_seed_incremental_append(self):
        with isolated(2) as db:
            with self.assertRaises(RuntimeError), db._db_lock, db._tx(db._conn):
                db._conn.execute("DELETE FROM memory_episodic")
                db._rebuild_snapshot_locked()
                raise RuntimeError("rollback")
            self.assertEqual(append(db, 1)["pending_turns"], 1)
            self.assertEqual(len(db._snapshot.episodic_memories), 2)
            self.assert_fresh(db)

    def test_concurrent_append_and_independent_writer(self):
        with isolated(8) as db, ThreadPoolExecutor(max_workers=6) as workers:
            rows = list(workers.map(lambda i: append(db, i), range(90)))
            self.assertEqual(sorted(row["pending_turns"] for row in rows), list(range(1, 91)))
            self.assertEqual(len({r["archive_id"] for r in rows}), 90)
            peer = ltm.LongTermMemoryConsolidator(db.db_path, ltm_config={}, pool=object())
            try:
                results = list(workers.map(lambda i: append(peer if i % 2 else db, i), range(90, 150)))
                self.assertTrue(all(row["ok"] for row in results))
                self.assertEqual(append(db, 150)["pending_turns"], 151)
                self.assert_fresh(db)
            finally:
                peer.close()

    def test_consolidate_undo_clear_and_degrade(self):
        with isolated(5) as db:
            append(db, 1)
            self.assertTrue(db.consolidate_now()["triggered"])
            self.assertEqual(append(db, 2)["pending_turns"], 1)
            self.assertEqual(db.undo_last_consolidation()[0], 200)
            self.assertEqual(append(db, 3)["pending_turns"], 3)
            self.assert_fresh(db)
            db.clear_by_scope("session")
            self.assertEqual(append(db, 4)["pending_turns"], 4)
            db._conn.close()  # Exercise the real in-memory recovery path.
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertTrue(append(db, 5)["ok"])
            self.assertTrue(db.degraded_to_memory)
            self.assertEqual(len(db._snapshot.episodic_memories), 5)
            self.assertEqual(append(db, 6)["pending_turns"], 2)
            self.assert_fresh(db)
            db.clear_by_scope("all")
            self.assertEqual(append(db, 7)["pending_turns"], 1)
            self.assertFalse(db._snapshot.episodes_by_id)
            self.assert_fresh(db)


if __name__ == "__main__":
    if "--bench" in sys.argv:
        bench()
    else:
        unittest.main()
