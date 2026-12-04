
from uuid import uuid4

from chat_memory import (
    create_chat_session,
    save_chat_message,
    get_chat_history,
    get_chat_session_details,
    count_chat_sessions,
    delete_chat_session,
)

# Generate a temporary test session
session_id = str(uuid4())

try:
    # 1. Create session
    create_chat_session(session_id)
    print("1. Session created successfully")

    # 2. Save messages
    save_chat_message(session_id, "user", "Test message from OpsPilot")
    save_chat_message(session_id, "assistant", "Test response from OpsPilot")
    print("2. Messages saved successfully")

    # 3. Retrieve history
    history = get_chat_history(session_id)
    print("3. Chat history:", history)

    # 4. Retrieve session details
    details = get_chat_session_details(session_id)
    print("4. Session details:", details)

    # 5. Count sessions
    total = count_chat_sessions()
    print("5. Total sessions:", total)

    assert len(history) == 2
    assert details is not None
    assert len(details["messages"]) == 2

    print("\nAll chat memory tests passed!")

finally:
    # Remove only the temporary test session
    delete_chat_session(session_id)
    print("Test session cleaned up")
