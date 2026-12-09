"""Small local demo for the RQ1 deterministic event extractor."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rq1_controller.event_extractor import PreferenceEventExtractor

extractor = PreferenceEventExtractor()
examples = [
    "I prefer concise answers.",
    "For coding, use Python.",
    "For this task, use simple language.",
    "I don't want examples.",
    "Use Java instead of Python.",
]
for turn, utterance in enumerate(examples, start=1):
    result = extractor.extract(
        utterance,
        source_turn=turn,
        lifecycle_context={"task_id": "demo-task"},
    )
    print(f"\nINPUT: {utterance}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
