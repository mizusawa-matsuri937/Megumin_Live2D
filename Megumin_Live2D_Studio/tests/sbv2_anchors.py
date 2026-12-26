"""Reviewed SHA-256 transitions. No filesystem reads or alternative accepted digests.

Tasks 7–9 already pin the Phase 1 changes. Tasks 10–14 read the original
pre-Phase-1 manifests directly from the archived tasks.md documents.
"""
AUDIO = "js/audio-dynamics.js"
BUS = "js/tts-audio-bus.js"
PERSONA = "prompts/persona.txt"
LLM = "llm_client.py"
ENV_EXAMPLE = ".env.example"
T_GEM = "tests/test_gemini_hydrogen.py"
T7 = "tests/test_task7_costume_system.py"
T8 = "tests/test_task8_long_term_memory.py"
HELIUM_OLD = {
    LLM: "5ff89e04ec04e8b71cf2b323b693ce969c1bcc6bb92888ce23b2a0e0ff052de6",
    ENV_EXAMPLE: "5c0ec53aabaaa79237fa992f31afb5264c3f91f105744c0e152336270e6a527d",
    T_GEM: "eec5b5db212648091ae65ce3f7a2923aa9a191f0d1a7a4a74dce31c65b40ef3f",
}
PHASE1 = {
    AUDIO: "6f14fa51d08f7766ef7d2c1f766f5bf84c2e22d10f0b162e9834fa4dc4407c75",
    BUS: "07ebc05b1bcfe10819907f8ea99210d812683e81e8337b7824aa0a996a4b05d5",
    PERSONA: "8db6c7266b2e4507539834283817f0b0df8cdddd31b933c12e163393b2c6d47e",
    T7: "d055c0bff3a9e88d7c4af4a6218785a97cc8725b5e1cc6420193eedca52028f8",
    T8: "8b505747fbf5f8652d5a4a0594e0b2a2e9237231941435f19f175449749cd830",
}
ARCHIVED = {
    "prompts/persona.txt": "f31d121b2fb672e6b64fe23eade89d144903795e13e73cb75e6dffc1c5500721",
    "js/lipsync-engine.js": "e66ddf0a1e1a42106dc09660e3561eb2d451b2fbf20a045b348ff8b1acce0be3",
    "tests/test_task4_exhausted_and_audio_dynamics.py": "0c53dd4765123f5b0ea241b2b8863f8a50099472bbee51041a1ce58fcea84e64",
    AUDIO: "950de5476aa5b9a9db7c28a04473c7fa2498d6fcedc35d726d9a0a9ed3f2dc29",
    BUS: "f90aa91e46dd8ea9f840b2f6dda73f8fef95b89d999d677ffe80b7b2334318f2",
    T7: "dcbc0b2ee37c169269dbb9ff54db63f90e8f02d80e8ee60f4abb9a21c1745128",
    T8: "750b1744db067a35350d4dd41277381faea937d477b4ac117a6662f39ed73592",
}
ARCHIVED_12 = {
    "js/dialogue-controller.js": "6bd8b178b1a4f52034730def99dd5ea330120c2b216daef5239891e201331433",
    "tests/suite_task9_agent_brain.py": "83ce8f16ce0be9a8156fe35993336004d934749640d8399bfca4ed84de8ba39c",
    "tests/suite_task10_pet_bridge.py": "362c2e31950f273e3dba646daf61a6075a09bdb5c31d97b305939a13679da6b7",
    "tests/suite_task11_pet_ux.py": "8795d1bf567c8a64d586fb6f134651337fd52a5a4489029c82dd64fce69430d8",
}
CURRENT = {
    PERSONA: "c3e36581bb4b9c1c7e879529523cbebc078efb23c7a7864058d91c05c6175737",
    "js/lipsync-engine.js": "f2ac4ba5674271539d82690e5e83c658aae732cde746f3e9f0e6faa4c88c041e",
    "tests/test_task4_exhausted_and_audio_dynamics.py": "a2be006724d8369feff7b823f76046a65dda2a14a0299e54c65195af0f453f3d",
    AUDIO: "195b8d7b77a9c26368d7e1db016f9db19ef354c86cedd7d69e4128af9da06bec",
    BUS: "b1437e2038a8509b9ca8241572bdc849f53953b7f5cb76990252637dfae0172e",
    LLM: "4728ebda77007b1503add13d5a0abac93494b554fd2828a61dbc38ff1791ae80",
    ENV_EXAMPLE: "2e3c75c7fa2413995e02abd054cf3119b753e19c30d1e0768589b85e0b4507fa",
    T_GEM: "f15ea40b8799ec07f2c82df954322730a31b580c0124549c89b366108ac008d6",
    "js/dialogue-controller.js": "7e8005c87031e025e3e2fc2916037e016d03cd6810d1185be2bea77f5b35310f",
    "start.sh": "43c197a935b641762125ebd541617a7c41b82af86b8ad4ac6dfc166dc101db7f",
    T7: "11849ef55cf1318da9dfff49d5c53f736bf94bc88a873331cdec88eac2076f97",
    T8: "16a3559828f5665fd2ea4553d8ad6648d4f49a27980b4128354ee638ba98f4e4",
    "tests/suite_task9_agent_brain.py": "d35b7d8c0feb576c9ff7cb397df3753e4599f991c1f53e212553f7e4f9a02dd4",
    "tests/suite_task10_pet_bridge.py": "b60bf5596a62c8629aac081de42c7dfa105f622eaf43bdc1c30440b08289c869",
    "tests/suite_task11_pet_ux.py": "22c227a2df22fb12b9762f12f7dc9ff4f57eb7fb9f4a2aee7d81b3e82ea5f3cd",
    "tests/suite_task12_vision_memory_and_ux.py": "24ecf9b9599653ad92978b5b9c88ad1da2b097be786619b3ae3d91765f16936d",
}


def current(task, anchors, *, tests=False):
    """Require every expected old digest before substituting one new digest per path."""
    if task == 7:
        paths = (T7,) if tests else (AUDIO, BUS)
        old = {p: PHASE1[p] for p in paths}
    elif task == 8:
        if tests:
            old = {T7: PHASE1[T7], T_GEM: HELIUM_OLD[T_GEM]}
        else:
            old = {
                AUDIO: PHASE1[AUDIO],
                BUS: PHASE1[BUS],
                PERSONA: PHASE1[PERSONA],
                LLM: HELIUM_OLD[LLM],
                ENV_EXAMPLE: HELIUM_OLD[ENV_EXAMPLE],
            }
    elif 9 <= task <= 14:
        old = dict(PHASE1 if task == 9 else ARCHIVED)
        old.update(HELIUM_OLD)
        old["start.sh"] = "a988ff2b2dbb40a55a635c102de6c50bd5d8739b464e88246098ffa57597fcea"
        if task >= 12:
            old.update(ARCHIVED_12)
        if task >= 13:
            old["tests/suite_task12_vision_memory_and_ux.py"] = "aefab124c141b524bec4c06a196f503de5d671786793529c8c69bffb3238cd9d"
    else:
        raise ValueError(task)
    result = anchors.copy()
    for rel, previous in old.items():
        key = "Megumin_Live2D_Studio/" + rel if task >= 9 else rel
        if tests:
            key = rel.removeprefix("tests/")
        if anchors.get(key) != previous:
            raise AssertionError(f"Task {task} historical SHA-256 mismatch: {key}")
        result[key] = CURRENT[rel]
    return companion(result, tests=tests)


# Reviewed companion changes, applied *after* the SBV2 transitions. Match both
# the path and predecessor. No current-file reads and no acceptance of old bytes.
_COMPANION = {
    # Live language protocol, voice preference, factual retrieval and subtitle pairing.
    PERSONA: (CURRENT[PERSONA], "298ae10d2e7c3a6435d04cca3bca12bcc96d8deaf8accb2fa7a908159388f72d"),
    "memory_store.py": ("3cd866f1d8db093be4933b6a2ed89ef69461a65dd0ac0b4e0f6b737bbdae1fff",
                        "e257f9dfa33904fafeb70ad9b7c3eb1905bed4dc439f14dbfcf7fbf5aed20a0a"),
    "rag_retriever.py": ("47dd45e8d9e287c2b33149145d98f5586f083d94364847360b63148728f9709f",
                         "bdd59ffab42d48d5c7c2d369f8723705978ec228116be0ee0b070b9ce833e2f7"),
    LLM: (CURRENT[LLM], "b4d4b9ac41dd97f691ed49e792cf85c15a9914fb2b07309314bf4d4640380e23"),
    # Motion-only wait and its stream/storage contract.
    "js/dialogue-controller.js": (CURRENT["js/dialogue-controller.js"],
                                  "7db724603a7f75a41c31077882ae3ddf52af2de8fc56946497af50a3c991f14e"),
    "tests/suite_task9_agent_brain.py": (CURRENT["tests/suite_task9_agent_brain.py"],
                                         "09d23438182fb45218efff5d992de19140b84218627952e5a7a5717fbe348e9f"),
    # One copy of each observation, speaker attribution, unchanged repeated lines.
    "tests/suite_task12_vision_memory_and_ux.py": (CURRENT["tests/suite_task12_vision_memory_and_ux.py"],
                                                  "88ef2c88315705b641a61f0947a7e10de7f1488a2a172e6d712d714635716d30"),
    # Validate voice, bilingual and costume protocol against offline provider output.
    "tests/test_task1_llm.py": ("1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
                                "3469333a299c3a314d5c63d338cac98d73d4c29088de6cd987b4e7dab07e519f"),
    "tests/test_task2_bilingual_persona.py": ("ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
                                             "7eea78e6fc1b6a4143680bd9bd694e814bd0c959d5fc7010f0a909fa47851905"),
    "tests/test_task2_knowledge_rag.py": ("000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
                                         "d8a9c988acae652aa9dca716c5436d3edac2bce7b3f17dd7b4a9769b5deeafe6"),
    "tests/test_task3_choreography_director.py": ("89adbc94e8e2327aff21374d6472a39944700b1c476ea73af57604b5f93caf4f",
                                                  "339058b78434a3fa91c36eaeeb6fc55e77a2e3d7aaee0551b115ff69fdfbf044"),
    "tests/test_task4_exhausted_and_audio_dynamics.py": (CURRENT["tests/test_task4_exhausted_and_audio_dynamics.py"],
                                                       "b44af45bfd151cba1335d02105789ff40eae16650df117cfe57d0a34137162cb"),
    "tests/test_task5_streaming_and_zero_desync.py": ("b9303cafcf25789439d1f3e266b37a23342ca5f1994faf64372f77a19f1df193",
                                                     "86ee1e87c915ef9217eace12e514d0218ad71a3857e54617f58db6ba26ae1bff"),
    T7: (CURRENT[T7], "9ba1d5c07f0c5280e60a0f1e7573fcb9cd2cce051e0eb48c52d0511cb33b191e"),
}


def companion(anchors, *, tests=False):
    result = anchors.copy()
    for key, digest in anchors.items():
        rel = "tests/" + key if tests else key.removeprefix("Megumin_Live2D_Studio/")
        if rel in _COMPANION:
            previous, current_digest = _COMPANION[rel]
            if digest != previous:
                raise AssertionError(f"Unexpected pre-companion anchor: {key}")
            result[key] = current_digest
    # Native DeepSeek transport supersedes the old all-Gemini attachment contract.
    s9 = "Megumin_Live2D_Studio/tests/suite_task9_agent_brain.py"
    if s9 in result:
        if result[s9] != "09d23438182fb45218efff5d992de19140b84218627952e5a7a5717fbe348e9f":
            raise AssertionError("Unexpected pre-native-vision test revision")
        result[s9] = "ace48c5fcf1b238b5bf2b38034e9aee3b0ff2749064385ecc242f74494957140"
    # Token counters and optional usage-only streaming chunks on the two native providers.
    for path in (LLM, "Megumin_Live2D_Studio/" + LLM):
        if path in result:
            if result[path] != "b4d4b9ac41dd97f691ed49e792cf85c15a9914fb2b07309314bf4d4640380e23":
                raise AssertionError("Unexpected pre-metering LLM revision")
            result[path] = "3ae5c45ee6783028f246802fc62cc6f2f10552b99f5d9f5a4b46c67d9f7b46d0"
    s10 = "Megumin_Live2D_Studio/tests/suite_task10_pet_bridge.py"
    if s10 in result:
        if result[s10] != CURRENT["tests/suite_task10_pet_bridge.py"]:
            raise AssertionError("Unexpected pre-native-vision bridge test revision")
        result[s10] = "58438b767aae5dd24aa6e958cd9eb9992f1d00dce06bae481dd15ab9654e6cd6"
    # Every image route now uses the selected model, including standalone reads.
    for path, before, after in (
        (s9, "ace48c5fcf1b238b5bf2b38034e9aee3b0ff2749064385ecc242f74494957140",
         "fc19299ec067acf69654fad81e49e2064452630b909747829fef721dcd61fcb0"),
        (s10, "58438b767aae5dd24aa6e958cd9eb9992f1d00dce06bae481dd15ab9654e6cd6",
         "17c83003b510153746a0609c01c5a3f7a79c2ee9581abe07c8fd03374bdc1f46"),
        ("Megumin_Live2D_Studio/tests/suite_task12_vision_memory_and_ux.py",
         "88ef2c88315705b641a61f0947a7e10de7f1488a2a172e6d712d714635716d30",
         "ab792fe13da68a4236f1e6ea6e66792d8c11bd242951d658c12965142882a316"),
    ):
        if path in result:
            if result[path] != before:
                raise AssertionError(f"Unexpected prior routing test revision: {path}")
            result[path] = after
    # OpenAI Responses profiles, isolated key and six-profile API contract.
    revisions = {
        LLM: ("3ae5c45ee6783028f246802fc62cc6f2f10552b99f5d9f5a4b46c67d9f7b46d0",
               "039f4ce139734cb291c50445617f9a33dce925cfc5395eb879c5e19af0781b3e"),
        ENV_EXAMPLE: ("2e3c75c7fa2413995e02abd054cf3119b753e19c30d1e0768589b85e0b4507fa",
               "faa9a4ac3ef190a6f4d274e09a06b19c32cb38635c37b2ae31c572dccfea9948"),
        T_GEM: ("f15ea40b8799ec07f2c82df954322730a31b580c0124549c89b366108ac008d6",
               "292e37056e1828b8a0002a5d9d571db90b6613bd6369a02d3c058bd81b58f5b2"),
    }
    for key, digest in result.items():
        rel = "tests/" + key if tests else key.removeprefix("Megumin_Live2D_Studio/")
        if rel in revisions:
            before, after = revisions[rel]
            if digest != before:
                raise AssertionError(f"Unexpected pre-OpenAI revision: {key}")
            result[key] = after
    # Opt-in speculative synthesis only; preserve the pinned playback contract.
    controller = "Megumin_Live2D_Studio/js/dialogue-controller.js"
    if controller in result:
        if result[controller] != "7db724603a7f75a41c31077882ae3ddf52af2de8fc56946497af50a3c991f14e":
            raise AssertionError("Unexpected pre-L3 dialogue controller revision")
        result[controller] = "063c1e0dfb359beba429e6df810307c624a221b6864ef44ee81258f29052e89f"
    # L3 Step 1 early-publish streaming (stream_start/stream_append/stream_done) preserving prefetch/cancel.
    if controller in result:
        if result[controller] != "063c1e0dfb359beba429e6df810307c624a221b6864ef44ee81258f29052e89f":
            raise AssertionError("Unexpected pre-L3-stream dialogue controller revision")
        result[controller] = "b9a52a877edf2e7459a738d2c1d9be51ac49d2e44e98b131cab56c3ed5fed1a7"
    # L3 Step 1 polish: do not drop silent-bubble streaming utterances on unrelated sync snapshots.
    if controller in result:
        if result[controller] != "b9a52a877edf2e7459a738d2c1d9be51ac49d2e44e98b131cab56c3ed5fed1a7":
            raise AssertionError("Unexpected pre-silent-bubble-fix dialogue controller revision")
        result[controller] = "30affb5f52caceeb67241c5796ca7da8403e2aedc72c451084817e230ff036ff"
    # L3 scoped requests, one transport deadline, scoped playback and actual audio edges.
    l3_video = {
        LLM: ("039f4ce139734cb291c50445617f9a33dce925cfc5395eb879c5e19af0781b3e",
              "0cd16f3ddfe7afba70afeff0f8373ed3d5ef5b9e351f36be72a68693e7cc59a5"),
        BUS: ("b1437e2038a8509b9ca8241572bdc849f53953b7f5cb76990252637dfae0172e",
              "7b8a6174db64a7041a91cd1585d736fd76d6c624c4c96965d876d8eb7b9e2e11"),
        "js/dialogue-controller.js": (
            "30affb5f52caceeb67241c5796ca7da8403e2aedc72c451084817e230ff036ff",
            "6aa4dc0be58ea4061c5d23a69c40c83d8a9c67d7aa08f2c6417bd12a8ceac97b"),
    }
    for key, digest in result.items():
        rel = key.removeprefix("Megumin_Live2D_Studio/")
        if rel in l3_video:
            before, after = l3_video[rel]
            if digest != before:
                raise AssertionError(f"Unexpected pre-L3 video revision: {key}")
            result[key] = after
    # Owner-only L3 voice preparation. Advance each pin from the exact scoped-playback revision.
    l3_voice = {
        LLM: ("0cd16f3ddfe7afba70afeff0f8373ed3d5ef5b9e351f36be72a68693e7cc59a5",
              "cb87272e38d3cc0d2c9940dabbc2340433cf208562600c693f83ed82c65e648d"),
        BUS: ("7b8a6174db64a7041a91cd1585d736fd76d6c624c4c96965d876d8eb7b9e2e11",
              "83e39d41ad5529decf62a348956efacccc7850fb0e23aec43d58a11f4640a34c"),
        "js/dialogue-controller.js": ("6aa4dc0be58ea4061c5d23a69c40c83d8a9c67d7aa08f2c6417bd12a8ceac97b",
                                      "9b3fda65d232be135fd9b1514767085870a6a603a1998f697f4fe59ea13f15ae"),
    }
    for key, digest in result.items():
        rel = key.removeprefix("Megumin_Live2D_Studio/")
        if rel in l3_voice:
            before, after = l3_voice[rel]
            if digest != before:
                raise AssertionError(f"Unexpected pre-L3 voice revision: {key}")
            result[key] = after
    # Window switches finish only the segment whose audio has started.
    for key in ("js/dialogue-controller.js", controller):
        if key in result:
            if result[key] != "9b3fda65d232be135fd9b1514767085870a6a603a1998f697f4fe59ea13f15ae":
                raise AssertionError(f"Unexpected pre-window-switch revision: {key}")
            result[key] = "b413b0dc8b1f87b598b7739a4a3907a01d04e31c8afbb86c4cf9fb7aa31a06ce"
    return result
