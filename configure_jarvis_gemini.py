"""Run once as NexBridge's local server operator; never share the key in chat."""
import getpass
import sys
from school_jarvis_gateway import KEY_PATTERN, MODEL, gemini_request, store_secret, GatewayError

def main():
    print("NexBridge EduOS - server-side Gemini configuration")
    print("Only use a Google AI Studio Free-tier project with billing disabled.")
    print("The key is encrypted for this Windows user. School apps never receive it.")
    if not sys.stdin.isatty():
        print("Run this interactively in a terminal."); return 1
    if input("Type FREE to confirm billing is disabled: ").strip() != "FREE":
        print("Cancelled. No secret stored."); return 1
    try:
        key = getpass.getpass("Paste Gemini API key (input is hidden): ").strip()
        if not KEY_PATTERN.fullmatch(key):
            print("Invalid Gemini API key format. No secret stored."); return 1
        reply = gemini_request(key, "Connection test.", "Reply exactly OK.")
        if reply.strip().lower().rstrip(".!") != "ok":
            print("Gemini did not pass the connection test. No secret stored."); return 1
        store_secret(key)
        print(f"Success: {MODEL} connected. Server key saved encrypted. Return to Jarvis.")
        return 0
    except (GatewayError, ValueError, RuntimeError, OSError) as error:
        print("Setup failed; no new key saved. Check free-tier access and retry.")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled."); return 1

if __name__ == "__main__":
    raise SystemExit(main())
