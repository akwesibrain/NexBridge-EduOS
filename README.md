# NexBridge EduOS
This checkout is a local School Admin demo with sample learners and a SQLite database.
Do not expose the demo server or use it to process production school records.

## Run locally
1. Run python serve.py from the repository root.
2. Open http://127.0.0.1:4173/login. The sign-in page links to the sample account details.
3. Run python -B -m unittest -v test_school_workflows to test against an isolated sample database.

The built-in sign-in uses sample credentials. Google sign-in needs a locally configured OAuth client
and the optional packages in requirements.txt. Live school services are not required for the demo.
Never commit database files, OAuth client files, or provider credentials.
