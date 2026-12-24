# AI Interview Simulator

Practice a behavioral interview by voice, then get specific feedback.

## Using it
1. Sign in with Google and accept the recording notice.
2. Optionally type a target role, pick Short (3) or Standard (5), and test your mic.
3. Press **Begin**, record a short voice intro (or skip it), answer aloud, press **Done answering**. Pauses never end your turn (3 min limit).
4. Read the report: top 3 fixes, per-answer notes, filler words, length, rambling, time to start.
5. **History** replays past interviews.

Beyond the spec: ignoring other voices, phone support, long-pause and pace measures, STAR check, stronger-opening
suggestion, highlighted fillers, replay question, progress chart, print/PDF.

## Run locally (Windows PowerShell)
    py -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    $env:OPENAI_API_KEY="..."
    $env:DEV_LOGIN="1"
    flask --app app run

Instead of setting variables each time, you can put them in a `.env` file in this folder
(`KEY=value`, one per line). It is git-ignored.
Open http://localhost:5000 and click "Local test sign-in".
To open Team view locally, also set `$env:TEAM_EMAILS="student@example.com"`.

## Deploy
1. Push this folder to a private GitHub repository.
2. Render: **New > Blueprint**, pick the repo. Enter your OpenAI key and `TEAM_EMAILS` /
   `INSTRUCTOR_EMAILS` (comma separated). Leave the Google values blank until step 3.
3. Google Cloud Console > APIs & Services > Credentials > **Create OAuth client ID** (Web).
   Redirect URI: `https://YOUR-APP.onrender.com/auth/callback`. Add the ID and secret in Render.
4. On the OAuth consent screen, **publish the app** ("In production"). In Testing mode,
   classmates can't sign in.
5. Never set `DEV_LOGIN` on the server (it is ignored on Render anyway).

## Limits to know
- Render's free web service sleeps after 15 minutes idle and takes about a minute to wake.
  A paid instance avoids this during peer review.
- Render's free database expires 30 days after creation.
- Set a monthly spending limit on your OpenAI account: any Google user can run 3 interviews a day.
- Voice matching can miss: it labels who spoke when and doesn't remove noise. Its model
  (`gpt-4o-transcribe-diarize`) also shuts down 2027-02-26.
- `whisper-1` shuts down 2027-02-26. Model names can be changed with `STT_MODEL` and `CHAT_MODEL`.
- Live captions appear only on computers with browser speech recognition.

## Development
`pip install pytest`, then `python -m pytest -q` (OpenAI is faked).
`python rerun.py interviews.json` reruns the analyzer on an export.
