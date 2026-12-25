# KAIZEN development copy (Phase 2: security)

Keep this in `C:\kaizen-dev`. Leave `C:\kaizen` as it is.

## Set up (PowerShell)

    cd C:\kaizen-dev
    py -3.12 set_key.py C:\kaizen\key.txt
    py -3.12 -m unittest discover -s tests -t .

The tests use stand-ins and press no real keys.

## Run

Say "shut down kaizen" to your normal copy first (only one copy can run), then:

    py -3.12 kaizen.py

Don't run `autostart.py` here. It refuses in this folder.

## What changed for you

- Say **"confirm"** (not "yes") to approve. Silence means no.
- Typing and Enter always ask first, and never go into a terminal or the Run box.
- After 45 quiet seconds KAIZEN sleeps. Say "kaizen wake up", or start with "Kaizen, ...".
- "Fix yourself" and "upgrade yourself" are off.
- Your key lives in Windows Credential Manager. No key.txt here.
- `kaizen.log` no longer records what you or KAIZEN say. `audit.log` records the actions the AI plans (not the built-in voice commands).
- Your old notes are not copied. To keep them: copy `C:\kaizen\memory.txt` here.

## Check on the laptop (cannot be tested without Windows)

1. `set_key.py` says saved, and a question gets an answer.
2. "Kaizen, open notepad and type hello": it asks, types only after "confirm".
3. "Kaizen, open PowerShell and type hello": PowerShell opens, nothing is typed.
4. Stay silent for a minute, then say "open calculator": nothing happens.
5. "Kaizen, open calculator": it opens.
6. "Remember to scan my notes": saved, camera stays off.
7. "Meet my parents": Bengali greeting. Then "talk in English".
8. "Scan this" and "what's the weather": still work as before.
9. Open `kaizen.log`: your sentences are not in it.

## Known limits

- A confirmation after the dashboard hides must be spoken; a Confirm button comes in Phase 3.
- Screen clicking relies on a word list and the AI's own "risky" flag.
- Error messages in the log can still include a search phrase.
- Eco Mode is not fixed yet (Phase 4).

## New 3D dashboard

- `reactor.js` is the React Three Fiber reactor, already built. You don't need Node.
- States come from KAIZEN: idle, asleep, listening, thinking, researching,
  executing, speaking, error. The mic level while listening is real; the
  speaking pulse is animation, not matched to the voice.
- Mic button pauses voice commands. "Kaizen wake up" or the button resumes.
- FULL FX / LIGHT FX: light mode has no glow, fewer particles, 30 frames a second.
- CPU temperature and OMEN mode show as unavailable: KAIZEN can't read them yet.
- F11 switches between fullscreen and a window.
- Not built yet: Electron app and the new transparent orb.
