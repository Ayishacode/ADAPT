"""Live MiniLM smoke test. Run with python test_topic_quick.py."""
from topic_detector import TopicSession

def main():
    session = TopicSession()
    turns = [
        ("My project uses AI to improve speech and communication.", "initializing"),
        ("We analyze speech to improve communication.", "on_topic"),
        ("Yesterday I watched a football match.", "topic_shift"),
        ("My favourite football player scored two goals in that match.", "on_topic"),
        ("Our AI project analyzes speech and communication.", "topic_shift"),
    ]
    errors = 0
    for text, expected in turns:
        r = session.analyze(text)
        print(text, r["topic_status"], "expected", expected)
        errors += int(r["topic_status"] != expected)
    print(f"{len(turns)-errors}/{len(turns)} statuses matched")
    return int(errors > 0)

if __name__ == "__main__":
    raise SystemExit(main())
