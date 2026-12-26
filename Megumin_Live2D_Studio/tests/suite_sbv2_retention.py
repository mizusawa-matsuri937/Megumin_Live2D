"""The idle inference loop must release the previous job before blocking."""
import gc
import importlib
import threading
import unittest
import weakref


class Payload:
    pass


class Engine:
    def pcm(self, *, clauses, cancelled):
        yield Payload()


class IdleProbe(importlib.import_module("worker_sbv2_jp").Inference):
    def __init__(self, cancel):
        # Run synchronously with one fake job, no model load or worker thread.
        self.engine = Engine()
        self.cancel = cancel
        self.refs = {}

    def next_job(self):
        if self.refs:
            gc.collect()
            self.retained = [k for k, ref in self.refs.items() if ref() is not None]
            raise StopIteration
        clause = Payload()
        cancelled = threading.Event()
        if self.cancel:
            cancelled.set()
        refs = self.refs

        class Output:
            def put(self, item):
                if item is not None:
                    refs['pcm'] = weakref.ref(item)

        output = Output()
        refs.update(clause=weakref.ref(clause), output=weakref.ref(output), cancel=weakref.ref(cancelled))
        return '/synth_stream', {'clauses': [clause]}, output, cancelled


class TestSpeechRetention(unittest.TestCase):
    def test_waiting_for_another_job_does_not_hold_a_finished_or_cancelled_preview(self):
        for cancel in [False, True]:
            with self.subTest(cancel=cancel):
                worker = IdleProbe(cancel)
                with self.assertRaises(StopIteration):
                    worker.run()
                self.assertEqual('pcm' in worker.refs, not cancel)
                self.assertEqual(worker.retained, [])
