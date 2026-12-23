# -*- coding: utf-8 -*-
"""
Warehouse Ops 5v5 WebSocket server.
Compatible with the message protocol used by the supplied index.html.
For hobby/testing use. Add authentication, rate limits and authoritative
movement/weapon validation before running a public competitive service.
"""
import asyncio
import json
import os
import random
import string
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional

from aiohttp import web, WSMsgType

PORT = int(os.environ.get("PORT", "10000"))
MAX_PLAYERS = 10
TARGET_SCORE = 25
RESPAWN_SECONDS = 3.0
ALLOWED_MAPS = {"warehouse", "desert", "rooftop"}
WEAPON_DAMAGE = {
    "rifle": 28, "ak": 30, "m4": 28, "pistol": 20,
    "shotgun": 45, "sniper": 90, "smg": 22,
}

@dataclass
class Player:
    ws: web.WebSocketResponse
    id: str
    name: str
    team: str
    room: str
    map_id: str
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    yaw: float = 0.0
    pitch: float = 0.0
    crouch: float = 0.0
    speed_norm: float = 0.0
    weapon_id: str = "rifle"
    hp: int = 100
    alive: bool = True
    joined: float = field(default_factory=time.time)

    def public(self):
        return {
            "id": self.id, "name": self.name, "team": self.team,
            "x": self.x, "y": self.y, "z": self.z, "yaw": self.yaw,
            "pitch": self.pitch, "crouch": self.crouch,
            "speedNorm": self.speed_norm, "weaponId": self.weapon_id,
            "hp": self.hp, "maxHp": 100, "alive": self.alive,
        }

@dataclass
class Room:
    code: str
    map_id: str
    players: Dict[str, Player] = field(default_factory=dict)
    ally_score: int = 0
    enemy_score: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

rooms: Dict[str, Room] = {}
clients = set()

def clean_name(value):
    value = str(value or "Operator").strip()
    return "".join(c for c in value if c.isalnum() or c in " _-")[:18] or "Operator"

def clean_map(value):
    return value if value in ALLOWED_MAPS else "warehouse"

def new_code():
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(random.choice(alphabet) for _ in range(6))
        if code not in rooms:
            return code

def spawn_for(team):
    # Keep players close to the map origin; the game engine handles the map geometry.
    return {"x": random.uniform(-2.0, 2.0), "y": 0, "z": -3.0 if team == "ally" else 3.0}

async def send(ws, payload):
    if not ws.closed:
        await ws.send_str(json.dumps(payload, separators=(",", ":")))

async def broadcast(room, payload, exclude=None):
    dead = []
    for p in list(room.players.values()):
        if p.ws is exclude:
            continue
        try:
            await send(p.ws, payload)
        except Exception:
            dead.append(p.id)
    for pid in dead:
        await remove_player(room, pid)

async def remove_player(room, pid):
    p = room.players.pop(pid, None)
    if not p:
        return
    await broadcast(room, {"type": "player:leave", "id": pid, "count": len(room.players)})
    if not room.players:
        rooms.pop(room.code, None)

async def respawn_later(room_code, player_id):
    await asyncio.sleep(RESPAWN_SECONDS)
    room = rooms.get(room_code)
    if not room:
        return
    p = room.players.get(player_id)
    if not p or p.ws.closed:
        return
    point = spawn_for(p.team)
    p.x, p.y, p.z = point["x"], point["y"], point["z"]
    p.hp, p.alive = 100, True
    await broadcast(room, {
        "type": "player:respawn", "id": p.id,
        "x": p.x, "z": p.z, "hp": p.hp
    })

async def reset_match(room):
    room.ally_score = room.enemy_score = 0
    for p in room.players.values():
        point = spawn_for(p.team)
        p.x, p.y, p.z = point["x"], point["y"], point["z"]
        p.hp, p.alive = 100, True
    await broadcast(room, {
        "type": "match:reset", "allyScore": 0, "enemyScore": 0,
        "mapId": room.map_id, "players": [p.public() for p in room.players.values()]
    })

async def handle_message(room, player, msg):
    kind = msg.get("type")
    if kind == "state":
        try:
            player.x = max(-500, min(500, float(msg.get("x", player.x))))
            player.y = max(-20, min(100, float(msg.get("y", player.y))))
            player.z = max(-500, min(500, float(msg.get("z", player.z))))
            player.yaw = float(msg.get("yaw", player.yaw))
            player.pitch = float(msg.get("pitch", player.pitch))
            player.crouch = float(msg.get("crouch", player.crouch))
            player.speed_norm = float(msg.get("speedNorm", player.speed_norm))
            player.weapon_id = str(msg.get("weaponId", player.weapon_id))[:32]
        except (TypeError, ValueError):
            return
        if player.alive:
            await broadcast(room, {"type": "player:state", "id": player.id,
                "x": player.x, "y": player.y, "z": player.z, "yaw": player.yaw,
                "pitch": player.pitch, "crouch": player.crouch,
                "speedNorm": player.speed_norm}, exclude=player.ws)

    elif kind == "fire":
        await broadcast(room, {"type": "player:fire", "id": player.id,
            "weaponId": str(msg.get("weaponId", player.weapon_id))[:32],
            "ex": float(msg.get("ex", player.x)),
            "ey": float(msg.get("ey", player.y + 1.4)),
            "ez": float(msg.get("ez", player.z))}, exclude=player.ws)

    elif kind == "hit":
        target = room.players.get(str(msg.get("targetId", "")))
        if not player.alive or not target or not target.alive or target.team == player.team:
            return
        weapon = str(msg.get("weaponId", player.weapon_id))[:32].lower()
        damage = WEAPON_DAMAGE.get(weapon, 28)
        headshot = bool(msg.get("headshot"))
        if headshot:
            damage = min(100, int(damage * 1.7))
        target.hp = max(0, target.hp - damage)
        await send(target.ws, {"type": "player:damaged", "hp": target.hp,
            "fromX": player.x, "fromZ": player.z})
        if target.hp <= 0:
            target.alive = False
            if player.team == "ally":
                room.ally_score += 1
            else:
                room.enemy_score += 1
            outcome = "none"
            if room.ally_score >= TARGET_SCORE:
                outcome = "victory"
            elif room.enemy_score >= TARGET_SCORE:
                outcome = "defeat"
            await broadcast(room, {
                "type": "player:killed", "killerId": player.id,
                "victimId": target.id, "killerName": player.name,
                "victimName": target.name, "killerTeam": player.team,
                "victimTeam": target.team, "weapon": weapon,
                "headshot": headshot, "allyScore": room.ally_score,
                "enemyScore": room.enemy_score, "outcome": outcome
            })
            if outcome != "none":
                asyncio.create_task(reset_after_delay(room.code))
            else:
                asyncio.create_task(respawn_later(room.code, target.id))

    elif kind == "heal":
        # Healing is handled locally by the game; this message is accepted for protocol compatibility.
        return

    elif kind == "map:change":
        room.map_id = clean_map(msg.get("mapId"))
        for p in room.players.values():
            p.map_id = room.map_id

async def reset_after_delay(code):
    await asyncio.sleep(5)
    room = rooms.get(code)
    if room and room.players:
        await reset_match(room)

async def websocket_handler(request):
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=64 * 1024)
    await ws.prepare(request)
    clients.add(ws)
    player = None
    room = None
    try:
        async for packet in ws:
            if packet.type == WSMsgType.TEXT:
                try:
                    msg = json.loads(packet.data)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if player is None:
                    if msg.get("type") != "join":
                        await send(ws, {"type": "error", "message": "Send join first."})
                        continue
                    requested = str(msg.get("roomCode") or "PUBLIC").upper()[:12]
                    code = "PUBLIC" if requested == "PUBLIC" else requested
                    room = rooms.get(code)
                    if room is None:
                        room = Room(code=code, map_id=clean_map(msg.get("mapId")))
                        rooms[code] = room
                    if len(room.players) >= MAX_PLAYERS:
                        await send(ws, {"type": "error", "message": "Room is full (10 players maximum)."})
                        await ws.close()
                        break
                    if room.map_id not in ALLOWED_MAPS:
                        room.map_id = clean_map(msg.get("mapId"))
                    allies = sum(1 for p in room.players.values() if p.team == "ally")
                    enemies = sum(1 for p in room.players.values() if p.team == "enemy")
                    team = "ally" if allies <= enemies else "enemy"
                    pid = uuid.uuid4().hex[:12]
                    point = spawn_for(team)
                    player = Player(ws=ws, id=pid, name=clean_name(msg.get("name")),
                        team=team, room=code, map_id=room.map_id,
                        x=point["x"], y=0, z=point["z"])
                    existing = [p.public() for p in room.players.values()]
                    room.players[pid] = player
                    await send(ws, {
                        "type": "welcome", "playerId": pid, "roomCode": code,
                        "team": team, "players": existing + [player.public()],
                        "allyScore": room.ally_score, "enemyScore": room.enemy_score,
                        "mapId": room.map_id, "spawn": point
                    })
                    await broadcast(room, {"type": "player:join",
                        "player": player.public(), "count": len(room.players)}, exclude=ws)
                else:
                    await handle_message(room, player, msg)
            elif packet.type in (WSMsgType.ERROR, WSMsgType.CLOSE, WSMsgType.CLOSED):
                break
    finally:
        clients.discard(ws)
        if player and room:
            await remove_player(room, player.id)
    return ws

async def health(request):
    return web.json_response({
        "status": "ok", "service": "Warehouse Ops 5v5",
        "active_rooms": len(rooms),
        "players_online": sum(len(r.players) for r in rooms.values())
    })

async def index(request):
    return web.Response(text=(
        "Warehouse Ops 5v5 multiplayer server is running. "
        "WebSocket endpoint: /ws ; health: /health"
    ), content_type="text/plain")

app = web.Application()
app.router.add_get("/", index)
app.router.add_get("/health", health)
app.router.add_get("/ws", websocket_handler)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=PORT)
