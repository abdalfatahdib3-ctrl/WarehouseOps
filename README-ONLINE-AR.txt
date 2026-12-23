WAREHOUSE OPS 5v5 — ONLINE SERVER (FREE HOSTING)
=================================================

WHAT IS INCLUDED
- index.html: your original game file, included without changing its content.
- server.py: Python + aiohttp WebSocket server using the game's existing protocol.
- render.yaml: free Render deployment blueprint.
- requirements.txt and Windows local test launcher.

DEPLOY FOR FREE (Render)
------------------------
1. Create a GitHub account and a Render account.
2. Create a NEW public or private GitHub repository named warehouse-ops-online.
3. Upload ALL files from this folder to the repository root.
4. In Render, choose New -> Blueprint (or deploy from the repository).
5. Connect the GitHub repository and apply render.yaml.
6. Wait for the service to become Live.
7. Open https://YOUR-SERVICE.onrender.com/health
   It should return JSON with status "ok".
8. In the game, open ONLINE MULTIPLAYER -> Server URL.
   Enter https://YOUR-SERVICE.onrender.com (not /ws).
   The game automatically converts HTTPS to WSS and adds /ws.
9. Save/connect. One player chooses Create Room and shares the
   six-character room code; friends enter that code. Quick Match
   uses the shared PUBLIC room.

FREE PLAN NOTES
---------------
- Free services can sleep after inactivity and the first connection
  after sleep may take a while.
- Free hosting has resource and bandwidth limits; it is for testing.
- WebSocket support is required; keep the service running as a web service.
- This server currently supports up to 10 human players per room.
- Existing 5v5 Bots/offline mode remains separate and does not need this server.

IMPORTANT TECHNICAL LIMITATIONS
-------------------------------
- The game HTML was preserved unchanged. The server implements the
  message names used by that HTML (join/state/fire/hit/heal/map:change).
- This is an initial playable multiplayer backend, not a hardened
  competitive server. Movement and hit reports are client-originated;
  do not use it for ranked/public competitive play without server-side
  simulation, authentication, anti-cheat, rate limits and persistence.
- Weapon damage uses a generic fallback mapping because the HTML client
  sends weapon IDs but does not publish a server-side damage table.
- No account system or persistent statistics are included.

LOCAL TEST
----------
Install Python 3, then double-click RUN-SERVER-WINDOWS.bat.
Open http://localhost:10000/health to check the server.
In the game, Server URL = http://localhost:10000
(Use two browser/game instances to test two players on one PC.)
