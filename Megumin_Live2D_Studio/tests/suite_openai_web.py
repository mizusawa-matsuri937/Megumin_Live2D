"""Exercise the Web Studio profile controls and chat payloads without a server."""

import json
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path


STUDIO = Path(__file__).resolve().parents[1]


class _ProfileButtons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []

    def handle_starttag(self, tag, attrs):
        button = dict(attrs)
        if tag == "button" and "data-model-profile" in button:
            self.buttons.append(button)


class WebModelSelection(unittest.TestCase):
    def test_openai_buttons_and_image_requests(self):
        html = _ProfileButtons()
        html.feed((STUDIO / "index.html").read_text(encoding="utf-8"))
        ids = [b["data-model-profile"] for b in html.buttons]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({"deepseek", "gemini_flash", "gemini_helium",
                         "openai_luna", "openai_terra", "openai_chat"} <= set(ids))
        for button in html.buttons:
            if button["data-model-profile"].startswith("openai_"):
                self.assertIn("OPENAI_API_KEY", button["title"])
        subprocess.run(
            ["node", "--input-type=module", "-e", """
                import assert from 'node:assert/strict';
                import { DialogueController } from './js/dialogue-controller.js';
                const ctrl = new DialogueController({clientId: 'studio-check'});
                for (const id of JSON.parse(process.argv[1])) {
                    ctrl.setModelProfile(id);
                    assert.equal(ctrl._buildChatRequestBody('test').model_profile, id);
                    ctrl.setModelProfile(null);
                    ctrl._applySyncSnapshotFields({model_profile:id});
                    const body = ctrl._buildChatRequestBody('test', {attachmentIds:['synthetic']});
                    assert.deepEqual(body.attachment_ids, ['synthetic']);
                    assert.equal(body.model_profile, id);
                }
            """, json.dumps(ids)],
            cwd=STUDIO,
            check=True,
            timeout=15,
        )
