#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
한국어 Rogue 재구현판 2.0
================================
외부 패키지 없이 Python 3만으로 실행되는 터미널 로그라이크.

핵심 기능
- 3x3 구획 기반 절차 생성 던전
- 방 / 복도 / 어두운 방 / 미로방 / 보물방 / 비밀문
- 시야(FOV)와 탐험한 지도 기억
- 턴제 이동과 전투, 경험치/레벨, 힘, 배고픔
- 무기 / 갑옷 / 반지 장착, 강화와 저주
- 물약 / 두루마리 / 지팡이 / 반지의 게임별 외형-정체 랜덤화
- 아이템 식별
- 다양한 함정
- 몬스터 특수 능력
- 아이템 던지기, 지팡이 발사
- 26층 옌더의 부적, 획득 후 지상 귀환
- 메시지 기록 / 상태창 / 도움말
- 저장 후 종료, 복원 시 저장파일 즉시 소멸하는 퍼머데스식 저장
- 사망 묘비와 점수

실행
    python rogue_ko_full.py
"""

from __future__ import annotations

import math
import os
import pickle
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

WIDTH = 64
HEIGHT = 22
MAX_DEPTH = 26
SAVE_PATH = Path(__file__).with_name("rogue_ko_save.dat") if "__file__" in globals() else Path("rogue_ko_save.dat")

# 내부 타일
VOID = " "
FLOOR = "."
CORRIDOR = "#"
DOOR = "+"
WALL_H = "-"
WALL_V = "|"
SECRET_H = "="
SECRET_V = "!"
STAIRS_DOWN = ">"
STAIRS_UP = "<"

DIRS_8 = {
    "h": (-1, 0), "j": (0, 1), "k": (0, -1), "l": (1, 0),
    "y": (-1, -1), "u": (1, -1), "b": (-1, 1), "n": (1, 1),
    "w": (0, -1), "a": (-1, 0), "s": (0, 1), "d": (1, 0),
    "8": (0, -1), "2": (0, 1), "4": (-1, 0), "6": (1, 0),
    "7": (-1, -1), "9": (1, -1), "1": (-1, 1), "3": (1, 1),
}

POTION_APPEARANCES = ["붉은", "푸른", "초록", "보라", "황금빛", "은빛", "검은", "유백색"]
POTION_EFFECTS = ["회복", "대회복", "독", "힘증가", "힘회복", "신속", "혼란", "괴물감지"]

SCROLL_APPEARANCES = [
    "ZELGO MER", "JUYED AWK YACC", "NR 9", "XIXAXA XOXAXA XUXAXA",
    "PRATYAVAYAH", "DAIYEN FOOELS", "LEP GEX VEN ZEA", "ELBIB YLOH",
]
SCROLL_EFFECTS = ["식별", "지도", "무기강화", "갑옷강화", "저주해제", "순간이동", "공포", "괴물혼란"]

WAND_APPEARANCES = ["참나무", "흑단", "상아", "철", "구리", "수정", "유리", "뼈"]
WAND_EFFECTS = ["마법탄", "화염", "냉기", "순간이동", "둔화", "변신", "빛", "생명흡수"]

RING_APPEARANCES = ["루비", "사파이어", "에메랄드", "오팔", "호박", "자수정", "진주", "흑요석"]
RING_EFFECTS = ["보호", "힘", "재생", "탐색", "은신", "명중", "공격", "굶주림"]

WEAPONS = [
    ("단검", 1, 4, 0),
    ("곤봉", 1, 5, 0),
    ("메이스", 1, 6, 0),
    ("장검", 1, 8, 1),
    ("창", 1, 7, 1),
    ("양손검", 2, 6, 1),
]
ARMORS = [
    ("가죽 갑옷", 2),
    ("징가죽 갑옷", 3),
    ("고리 갑옷", 4),
    ("비늘 갑옷", 5),
    ("사슬 갑옷", 6),
    ("판금 갑옷", 7),
]

MONSTERS = [
    # name, char, min_depth, hp, atk, def, xp, special
    ("큰쥐", "r", 1, 5, 3, 0, 4, ""),
    ("코볼트", "K", 1, 7, 4, 1, 6, ""),
    ("고블린", "g", 2, 10, 5, 1, 9, ""),
    ("오크", "O", 3, 13, 6, 2, 13, ""),
    ("독사", "S", 4, 11, 5, 1, 16, "drain_str"),
    ("홉고블린", "H", 5, 17, 7, 3, 22, ""),
    ("녹괴물", "R", 7, 18, 5, 4, 28, "rust"),
    ("님프", "N", 8, 15, 4, 3, 32, "steal"),
    ("망령", "W", 10, 23, 8, 4, 45, "drain_xp"),
    ("유령", "P", 12, 25, 9, 5, 55, "invisible"),
    ("트롤", "T", 14, 34, 11, 5, 72, "regen"),
    ("흡혈박쥐", "V", 16, 29, 10, 4, 80, "lifesteal"),
    ("악마", "D", 19, 40, 13, 7, 120, "confuse"),
    ("드래곤", "A", 22, 58, 16, 9, 200, "breath"),
]

TRAP_TYPES = ["구덩이", "곰덫", "수면가스", "순간이동", "독침", "함정문"]


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def sign(n: int) -> int:
    return (n > 0) - (n < 0)


def roll_dice(n: int, sides: int) -> int:
    return sum(random.randint(1, sides) for _ in range(max(0, n)))


@dataclass
class Room:
    x: int
    y: int
    w: int
    h: int
    dark: bool = False
    maze: bool = False
    treasure: bool = False

    @property
    def center(self) -> Tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    def contains(self, x: int, y: int) -> bool:
        return self.x < x < self.x + self.w - 1 and self.y < y < self.y + self.h - 1

    def random_inside(self) -> Tuple[int, int]:
        return (
            random.randint(self.x + 1, self.x + self.w - 2),
            random.randint(self.y + 1, self.y + self.h - 2),
        )


@dataclass
class Item:
    kind: str
    name: str
    char: str
    x: int = -1
    y: int = -1

    effect: str = ""
    appearance: str = ""
    quantity: int = 1
    charges: int = 0

    dice_n: int = 0
    dice_sides: int = 0
    hit_bonus: int = 0
    damage_bonus: int = 0
    armor: int = 0
    enchant: int = 0
    cursed: bool = False

    def display_name(self, game: "Game", identified: bool = False) -> str:
        curse = "저주받은 " if self.cursed and identified else ""
        ench = ""
        if self.kind in ("weapon", "armor") and (identified or self.enchant != 0):
            ench = f"{self.enchant:+d} "

        if self.kind == "potion":
            known = self.effect in game.known.get("potion", set()) or identified
            return f"{self.appearance} 물약" + (f" ({self.effect})" if known else "")
        if self.kind == "scroll":
            known = self.effect in game.known.get("scroll", set()) or identified
            return f"'{self.appearance}' 두루마리" + (f" ({self.effect})" if known else "")
        if self.kind == "wand":
            known = self.effect in game.known.get("wand", set()) or identified
            suffix = f" [{self.charges}회]" if known else ""
            return f"{self.appearance} 지팡이" + (f" ({self.effect})" if known else "") + suffix
        if self.kind == "ring":
            known = self.effect in game.known.get("ring", set()) or identified
            return f"{self.appearance} 반지" + (f" ({self.effect})" if known else "")
        if self.kind == "weapon":
            return f"{curse}{ench}{self.name}"
        if self.kind == "armor":
            return f"{curse}{ench}{self.name}"
        if self.kind == "gold":
            return f"금화 {self.quantity}개"
        return self.name


@dataclass
class Trap:
    x: int
    y: int
    kind: str
    revealed: bool = False
    triggered: bool = False


@dataclass
class Monster:
    name: str
    char: str
    x: int
    y: int
    hp: int
    max_hp: int
    attack: int
    defense: int
    xp: int
    special: str = ""
    asleep: int = 0
    confused: int = 0
    slowed: int = 0
    regen_counter: int = 0


@dataclass
class Player:
    x: int = 0
    y: int = 0

    hp: int = 28
    max_hp: int = 28
    level: int = 1
    xp: int = 0
    xp_next: int = 20

    strength: int = 16
    max_strength: int = 16
    base_attack: int = 2
    base_defense: int = 0

    hunger: int = 1200
    gold: int = 0
    turns: int = 0

    inventory: List[Item] = field(default_factory=list)
    weapon: Optional[int] = None
    armor: Optional[int] = None
    ring_left: Optional[int] = None
    ring_right: Optional[int] = None

    has_amulet: bool = False
    confused: int = 0
    blind: int = 0
    haste: int = 0
    held: int = 0
    detect_monsters: int = 0

    def ring_effects(self) -> List[str]:
        effects = []
        for idx in (self.ring_left, self.ring_right):
            if idx is not None and 0 <= idx < len(self.inventory):
                it = self.inventory[idx]
                if it.kind == "ring":
                    effects.append(it.effect)
        return effects


@dataclass
class Dungeon:
    depth: int
    tiles: List[List[str]]
    rooms: List[Room]
    monsters: List[Monster]
    items: List[Item]
    traps: List[Trap]
    seen: Set[Tuple[int, int]]
    up_pos: Tuple[int, int]
    down_pos: Tuple[int, int]


class Game:
    def __init__(self):
        self.player = Player()
        self.depth = 1
        self.levels: Dict[int, Dungeon] = {}
        self.message_log: List[str] = []
        self.running = True
        self.won = False
        self.dead_reason = ""
        self.turn_serial = 0

        # 외형 -> 효과의 대응은 매 새 게임마다 달라짐
        self.appearance_maps = {
            "potion": dict(zip(random.sample(POTION_APPEARANCES, len(POTION_APPEARANCES)),
                               random.sample(POTION_EFFECTS, len(POTION_EFFECTS)))),
            "scroll": dict(zip(random.sample(SCROLL_APPEARANCES, len(SCROLL_APPEARANCES)),
                               random.sample(SCROLL_EFFECTS, len(SCROLL_EFFECTS)))),
            "wand": dict(zip(random.sample(WAND_APPEARANCES, len(WAND_APPEARANCES)),
                             random.sample(WAND_EFFECTS, len(WAND_EFFECTS)))),
            "ring": dict(zip(random.sample(RING_APPEARANCES, len(RING_APPEARANCES)),
                             random.sample(RING_EFFECTS, len(RING_EFFECTS)))),
        }
        self.known: Dict[str, Set[str]] = {"potion": set(), "scroll": set(), "wand": set(), "ring": set()}

        # 시작 장비
        self.player.inventory.append(self.make_weapon("메이스", enchant=0, cursed=False))
        self.player.weapon = 0
        self.player.inventory.append(self.make_armor("고리 갑옷", enchant=0, cursed=False))
        self.player.armor = 1
        self.player.inventory.append(Item("food", "식량", "%"))
        self.player.inventory.append(Item("food", "식량", "%"))

        self.enter_level(1, from_direction="start")
        self.msg("파멸의 던전에 들어섰다. 26층의 옌더의 부적을 찾아 살아서 돌아오라.")

    # ---------- 메시지 ----------

    def msg(self, text: str):
        self.message_log.append(text)
        if len(self.message_log) > 200:
            self.message_log = self.message_log[-200:]

    @property
    def last_message(self) -> str:
        return self.message_log[-1] if self.message_log else ""

    # ---------- 아이템 생성 ----------

    def make_weapon(self, name: Optional[str] = None, enchant: Optional[int] = None, cursed: Optional[bool] = None) -> Item:
        row = next((r for r in WEAPONS if r[0] == name), random.choice(WEAPONS))
        nm, dn, ds, hit = row
        ench = random.choices([-1, 0, 1], [1, 7, 2])[0] if enchant is None else enchant
        crs = (ench < 0 and random.random() < 0.7) if cursed is None else cursed
        return Item("weapon", nm, ")", dice_n=dn, dice_sides=ds, hit_bonus=hit, damage_bonus=0,
                    enchant=ench, cursed=crs)

    def make_armor(self, name: Optional[str] = None, enchant: Optional[int] = None, cursed: Optional[bool] = None) -> Item:
        row = next((r for r in ARMORS if r[0] == name), random.choice(ARMORS))
        nm, ac = row
        ench = random.choices([-1, 0, 1], [1, 7, 2])[0] if enchant is None else enchant
        crs = (ench < 0 and random.random() < 0.7) if cursed is None else cursed
        return Item("armor", nm, "]", armor=ac, enchant=ench, cursed=crs)

    def make_magic_item(self, kind: str) -> Item:
        amap = self.appearance_maps[kind]
        appearance = random.choice(list(amap.keys()))
        effect = amap[appearance]
        if kind == "potion":
            return Item("potion", "물약", "!", appearance=appearance, effect=effect)
        if kind == "scroll":
            return Item("scroll", "두루마리", "?", appearance=appearance, effect=effect)
        if kind == "wand":
            return Item("wand", "지팡이", "/", appearance=appearance, effect=effect, charges=random.randint(3, 7))
        if kind == "ring":
            cursed = effect == "굶주림" or random.random() < 0.08
            return Item("ring", "반지", "=", appearance=appearance, effect=effect, cursed=cursed)
        raise ValueError(kind)

    def random_item(self, depth: int) -> Item:
        roll = random.random()
        if roll < 0.22:
            return self.make_magic_item("potion")
        if roll < 0.42:
            return self.make_magic_item("scroll")
        if roll < 0.55:
            return self.make_magic_item("wand")
        if roll < 0.66:
            return self.make_magic_item("ring")
        if roll < 0.77:
            return self.make_weapon()
        if roll < 0.86:
            return self.make_armor()
        if roll < 0.95:
            return Item("food", "식량", "%")
        return Item("gold", "금화", "$", quantity=random.randint(10, 40) + depth * 2)

    # ---------- 던전 생성 ----------

    def blank_tiles(self) -> List[List[str]]:
        return [[VOID for _ in range(WIDTH)] for _ in range(HEIGHT)]

    def generate_level(self, depth: int) -> Dungeon:
        tiles = self.blank_tiles()
        rooms: List[Room] = []

        cell_w = WIDTH // 3
        cell_h = HEIGHT // 3

        slots = list(range(9))
        removed = set(random.sample(slots, random.randint(0, 3)))

        for idx in slots:
            if idx in removed:
                continue
            col, row = idx % 3, idx // 3
            max_w = max(7, cell_w - 3)
            max_h = max(5, cell_h - 2)
            rw = random.randint(7, max_w)
            rh = random.randint(5, max_h)
            bx, by = col * cell_w, row * cell_h
            rx = bx + random.randint(1, max(1, cell_w - rw - 1))
            ry = by + random.randint(1 if row == 0 else 0, max(1, cell_h - rh))
            if ry + rh >= HEIGHT:
                ry = max(0, HEIGHT - rh - 1)

            dark = depth >= 5 and random.random() < min(0.45, 0.10 + depth * 0.012)
            maze = depth >= 8 and random.random() < 0.07
            room = Room(rx, ry, rw, rh, dark=dark, maze=maze)
            rooms.append(room)
            if maze:
                self.draw_maze_room(tiles, room)
            else:
                self.draw_room(tiles, room)

        if len(rooms) < 2:
            return self.generate_level(depth)

        # 연결성 보장: 가장 가까운 연결/미연결 방을 이어 spanning tree 구성
        connected = {0}
        unconnected = set(range(1, len(rooms)))
        edges: List[Tuple[int, int]] = []
        while unconnected:
            best = None
            best_dist = 10**9
            for a in connected:
                ax, ay = rooms[a].center
                for b in unconnected:
                    bx, by = rooms[b].center
                    d = abs(ax - bx) + abs(ay - by)
                    if d < best_dist:
                        best_dist = d
                        best = (a, b)
            assert best is not None
            a, b = best
            self.connect_rooms(tiles, rooms[a], rooms[b])
            edges.append((a, b))
            connected.add(b)
            unconnected.remove(b)

        # 루프 추가
        for _ in range(random.randint(1, 4)):
            a, b = random.sample(range(len(rooms)), 2)
            if (a, b) not in edges and (b, a) not in edges:
                ax, ay = rooms[a].center
                bx, by = rooms[b].center
                if abs(ax - bx) < WIDTH // 2 and abs(ay - by) < HEIGHT // 2:
                    self.connect_rooms(tiles, rooms[a], rooms[b])

        # 일부 문을 비밀문으로
        if depth >= 3:
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    if tiles[y][x] == DOOR and random.random() < min(0.18, depth * 0.006):
                        # 주변 형태에 따라 가로/세로 벽으로 위장
                        left = tiles[y][x-1] if x > 0 else VOID
                        right = tiles[y][x+1] if x + 1 < WIDTH else VOID
                        tiles[y][x] = SECRET_H if left in (WALL_H, SECRET_H) or right in (WALL_H, SECRET_H) else SECRET_V

        # 계단: 서로 먼 두 방
        up_room = rooms[0]
        up_pos = self.find_free_inside_raw(tiles, up_room)
        far_room = max(rooms, key=lambda r: abs(r.center[0] - up_pos[0]) + abs(r.center[1] - up_pos[1]))
        down_pos = self.find_free_inside_raw(tiles, far_room)
        tiles[up_pos[1]][up_pos[0]] = STAIRS_UP
        tiles[down_pos[1]][down_pos[0]] = STAIRS_DOWN

        dungeon = Dungeon(depth, tiles, rooms, [], [], [], set(), up_pos, down_pos)

        # 함정
        trap_count = max(0, depth // 4 + random.randint(0, 2))
        for _ in range(trap_count):
            x, y = self.random_empty_position(dungeon)
            dungeon.traps.append(Trap(x, y, random.choice(TRAP_TYPES)))

        # 일반 몬스터
        monster_count = random.randint(5, 8) + depth // 4
        for _ in range(monster_count):
            x, y = self.random_empty_position(dungeon)
            dungeon.monsters.append(self.make_monster(depth, x, y))

        # 일반 아이템
        for _ in range(random.randint(3, 6)):
            x, y = self.random_empty_position(dungeon)
            it = self.random_item(depth)
            it.x, it.y = x, y
            dungeon.items.append(it)

        # 보물방
        if depth >= 4 and len(rooms) >= 4 and random.random() < 0.16:
            candidates = [r for r in rooms if not r.maze]
            if candidates:
                tr = random.choice(candidates)
                tr.treasure = True
                for _ in range(random.randint(4, 7)):
                    x, y = self.random_empty_in_room(dungeon, tr)
                    it = self.random_item(depth + 3)
                    it.x, it.y = x, y
                    dungeon.items.append(it)
                for _ in range(random.randint(2, 4)):
                    x, y = self.random_empty_in_room(dungeon, tr)
                    dungeon.monsters.append(self.make_monster(depth + 3, x, y))

        # 옌더의 부적
        if depth == MAX_DEPTH and not self.player.has_amulet:
            x, y = self.random_empty_position(dungeon)
            dungeon.items.append(Item("amulet", "옌더의 부적", ",", x=x, y=y))

        return dungeon

    def draw_room(self, tiles, room: Room):
        for x in range(room.x, room.x + room.w):
            tiles[room.y][x] = WALL_H
            tiles[room.y + room.h - 1][x] = WALL_H
        for y in range(room.y, room.y + room.h):
            tiles[y][room.x] = WALL_V
            tiles[y][room.x + room.w - 1] = WALL_V
        for y in range(room.y + 1, room.y + room.h - 1):
            for x in range(room.x + 1, room.x + room.w - 1):
                tiles[y][x] = FLOOR

    def draw_maze_room(self, tiles, room: Room):
        # 외벽
        for x in range(room.x, room.x + room.w):
            tiles[room.y][x] = WALL_H
            tiles[room.y + room.h - 1][x] = WALL_H
        for y in range(room.y, room.y + room.h):
            tiles[y][room.x] = WALL_V
            tiles[y][room.x + room.w - 1] = WALL_V

        # 내부를 막고, 홀수 좌표 셀을 재귀 백트래킹으로 연결
        for y in range(room.y + 1, room.y + room.h - 1):
            for x in range(room.x + 1, room.x + room.w - 1):
                tiles[y][x] = VOID

        sx = room.x + 1
        sy = room.y + 1
        if sx % 2 == 0:
            sx += 1
        if sy % 2 == 0:
            sy += 1
        sx = min(sx, room.x + room.w - 2)
        sy = min(sy, room.y + room.h - 2)

        stack = [(sx, sy)]
        visited = {(sx, sy)}
        tiles[sy][sx] = CORRIDOR
        while stack:
            x, y = stack[-1]
            options = []
            for dx, dy in ((2,0),(-2,0),(0,2),(0,-2)):
                nx, ny = x + dx, y + dy
                if room.x < nx < room.x + room.w - 1 and room.y < ny < room.y + room.h - 1 and (nx, ny) not in visited:
                    options.append((nx, ny, dx, dy))
            if not options:
                stack.pop()
                continue
            nx, ny, dx, dy = random.choice(options)
            visited.add((nx, ny))
            tiles[y + dy//2][x + dx//2] = CORRIDOR
            tiles[ny][nx] = CORRIDOR
            stack.append((nx, ny))

        # 중심이 막혔으면 접근 가능하도록 작은 십자 통로
        cx, cy = room.center
        for x in range(min(cx, sx), max(cx, sx) + 1):
            if room.x < x < room.x + room.w - 1:
                tiles[cy][x] = CORRIDOR
        for y in range(min(cy, sy), max(cy, sy) + 1):
            if room.y < y < room.y + room.h - 1:
                tiles[y][cx] = CORRIDOR

    def connect_rooms(self, tiles, a: Room, b: Room):
        x1, y1 = a.center
        x2, y2 = b.center
        if random.random() < 0.5:
            bend_x = random.randint(min(x1, x2), max(x1, x2))
            self.carve_line(tiles, x1, y1, bend_x, y1)
            self.carve_line(tiles, bend_x, y1, bend_x, y2)
            self.carve_line(tiles, bend_x, y2, x2, y2)
        else:
            bend_y = random.randint(min(y1, y2), max(y1, y2))
            self.carve_line(tiles, x1, y1, x1, bend_y)
            self.carve_line(tiles, x1, bend_y, x2, bend_y)
            self.carve_line(tiles, x2, bend_y, x2, y2)

    def carve_line(self, tiles, x1, y1, x2, y2):
        dx, dy = sign(x2 - x1), sign(y2 - y1)
        x, y = x1, y1
        while True:
            if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                t = tiles[y][x]
                if t in (WALL_H, WALL_V):
                    tiles[y][x] = DOOR
                elif t == VOID:
                    tiles[y][x] = CORRIDOR
            if (x, y) == (x2, y2):
                break
            x += dx
            y += dy

    def find_free_inside_raw(self, tiles, room: Room) -> Tuple[int, int]:
        for _ in range(200):
            x, y = room.random_inside()
            if tiles[y][x] in (FLOOR, CORRIDOR):
                return x, y
        return room.center

    def random_empty_position(self, dungeon: Dungeon) -> Tuple[int, int]:
        for _ in range(3000):
            room = random.choice(dungeon.rooms)
            x, y = room.random_inside()
            if not self.tile_walkable(dungeon.tiles[y][x]):
                continue
            if (x, y) in (dungeon.up_pos, dungeon.down_pos):
                continue
            if any(m.x == x and m.y == y and m.hp > 0 for m in dungeon.monsters):
                continue
            if any(i.x == x and i.y == y for i in dungeon.items):
                continue
            if any(t.x == x and t.y == y for t in dungeon.traps):
                continue
            return x, y
        return dungeon.rooms[0].center

    def random_empty_in_room(self, dungeon: Dungeon, room: Room) -> Tuple[int, int]:
        for _ in range(300):
            x, y = room.random_inside()
            if self.tile_walkable(dungeon.tiles[y][x]) and not self.monster_at(x,y,dungeon) and not self.item_at(x,y,dungeon):
                return x, y
        return self.random_empty_position(dungeon)

    def make_monster(self, depth: int, x: int, y: int) -> Monster:
        available = [m for m in MONSTERS if m[2] <= depth]
        # 상위 몬스터는 깊을수록 자연스럽게 등장
        row = random.choice(available[-min(len(available), 6):] if depth > 8 else available)
        name, char, min_d, hp, atk, de, xp, special = row
        scale = 1.0 + max(0, depth - min_d) * 0.025
        mhp = max(2, int(hp * scale))
        return Monster(name, char, x, y, mhp, mhp, max(1,int(atk*scale)), max(0,int(de*scale)), max(1,int(xp*scale)), special)

    # ---------- 레벨 이동 ----------

    @property
    def dungeon(self) -> Dungeon:
        return self.levels[self.depth]

    def enter_level(self, depth: int, from_direction: str):
        if depth not in self.levels:
            self.levels[depth] = self.generate_level(depth)
        self.depth = depth
        d = self.dungeon
        if from_direction == "down":
            self.player.x, self.player.y = d.up_pos
        elif from_direction == "up":
            self.player.x, self.player.y = d.down_pos
        else:
            self.player.x, self.player.y = d.up_pos if depth > 1 else self.find_start_near_room(d)
        self.update_seen()

    def find_start_near_room(self, dungeon: Dungeon) -> Tuple[int,int]:
        # 1층 시작은 위 계단이 아니라 같은 방의 다른 바닥
        room = dungeon.rooms[0]
        for _ in range(100):
            x, y = room.random_inside()
            if self.tile_walkable(dungeon.tiles[y][x]) and (x,y) != dungeon.up_pos:
                return x,y
        return dungeon.up_pos

    def descend(self):
        if (self.player.x, self.player.y) != self.dungeon.down_pos:
            self.msg("여기에는 아래로 내려가는 계단이 없다.")
            return False
        if self.depth == MAX_DEPTH:
            self.msg("더 아래는 없다. 이 층 어딘가에 옌더의 부적이 있다.")
            return False
        if self.player.has_amulet:
            self.msg("이제 내려갈 이유가 없다. 지상으로 돌아가야 한다.")
            return False
        self.enter_level(self.depth + 1, "down")
        self.msg(f"지하 {self.depth}층으로 내려왔다.")
        return True

    def ascend(self):
        if (self.player.x, self.player.y) != self.dungeon.up_pos:
            self.msg("여기에는 위로 올라가는 계단이 없다.")
            return False
        if not self.player.has_amulet:
            self.msg("옌더의 부적을 얻기 전에는 위로 돌아갈 수 없다.")
            return False
        if self.depth == 1:
            self.won = True
            self.running = False
            self.msg("옌더의 부적을 들고 살아서 지상으로 돌아왔다!")
            return True
        self.enter_level(self.depth - 1, "up")
        self.msg(f"지하 {self.depth}층으로 올라왔다.")
        return True

    # ---------- 시야 ----------

    def tile_opaque(self, tile: str) -> bool:
        return tile in (VOID, WALL_H, WALL_V, SECRET_H, SECRET_V)

    def tile_walkable(self, tile: str) -> bool:
        return tile in (FLOOR, CORRIDOR, DOOR, STAIRS_DOWN, STAIRS_UP)

    def room_at(self, x: int, y: int) -> Optional[Room]:
        for r in self.dungeon.rooms:
            if r.contains(x, y):
                return r
        return None

    def line_of_sight(self, x0, y0, x1, y1) -> bool:
        dx = abs(x1-x0)
        dy = abs(y1-y0)
        x, y = x0, y0
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy

        while (x, y) != (x1, y1):
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
            if (x, y) == (x1, y1):
                return True
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
                return False
            if self.tile_opaque(self.dungeon.tiles[y][x]):
                return False
        return True

    def visible_cells(self) -> Set[Tuple[int,int]]:
        if self.player.blind > 0:
            return {(self.player.x, self.player.y)}

        room = self.room_at(self.player.x, self.player.y)
        radius = 4 if room and room.dark else 8
        vis = set()
        px, py = self.player.x, self.player.y

        # 밝은 일반 방 안에서는 방 전체를 보이게
        if room and not room.dark and not room.maze:
            for y in range(room.y, room.y + room.h):
                for x in range(room.x, room.x + room.w):
                    vis.add((x,y))

        for y in range(max(0, py-radius), min(HEIGHT, py+radius+1)):
            for x in range(max(0, px-radius), min(WIDTH, px+radius+1)):
                if (x-px)**2 + (y-py)**2 <= radius**2 and self.line_of_sight(px,py,x,y):
                    vis.add((x,y))
        vis.add((px,py))
        return vis

    def update_seen(self):
        self.dungeon.seen |= self.visible_cells()

    def tile_display(self, tile: str) -> str:
        if tile == SECRET_H:
            return WALL_H
        if tile == SECRET_V:
            return WALL_V
        return tile

    # ---------- 조회 ----------

    def monster_at(self, x: int, y: int, dungeon: Optional[Dungeon]=None) -> Optional[Monster]:
        d = dungeon or self.dungeon
        for m in d.monsters:
            if m.hp > 0 and m.x == x and m.y == y:
                return m
        return None

    def item_at(self, x: int, y: int, dungeon: Optional[Dungeon]=None) -> Optional[Item]:
        d = dungeon or self.dungeon
        for i in d.items:
            if i.x == x and i.y == y:
                return i
        return None

    def trap_at(self, x: int, y: int) -> Optional[Trap]:
        for t in self.dungeon.traps:
            if t.x == x and t.y == y:
                return t
        return None

    # ---------- 플레이어 능력치 ----------

    def weapon_item(self) -> Optional[Item]:
        idx = self.player.weapon
        return self.player.inventory[idx] if idx is not None and 0 <= idx < len(self.player.inventory) else None

    def armor_item(self) -> Optional[Item]:
        idx = self.player.armor
        return self.player.inventory[idx] if idx is not None and 0 <= idx < len(self.player.inventory) else None

    def attack_bonus(self) -> int:
        p = self.player
        bonus = p.base_attack + p.level // 2 + max(-3, (p.strength - 10)//2)
        w = self.weapon_item()
        if w:
            bonus += w.hit_bonus + w.enchant
        for eff in p.ring_effects():
            if eff == "명중":
                bonus += 2
        return bonus

    def defense_value(self) -> int:
        val = self.player.base_defense
        a = self.armor_item()
        if a:
            val += max(0, a.armor + a.enchant)
        for eff in self.player.ring_effects():
            if eff == "보호":
                val += 2
        return val

    def damage_roll(self) -> int:
        w = self.weapon_item()
        if w:
            dmg = roll_dice(w.dice_n, w.dice_sides) + w.damage_bonus + w.enchant
        else:
            dmg = random.randint(1,3)
        dmg += max(-2, (self.player.strength - 10)//3)
        for eff in self.player.ring_effects():
            if eff == "공격":
                dmg += 2
        return max(1, dmg)

    # ---------- 이동 / 전투 ----------

    def attempt_move(self, dx: int, dy: int) -> bool:
        p = self.player
        if p.held > 0:
            p.held -= 1
            self.msg("덫에 붙잡혀 움직일 수 없다!")
            return True

        if p.confused > 0 and random.random() < 0.5:
            dx, dy = random.choice(list(DIRS_8.values()))
            self.msg("혼란 때문에 엉뚱한 방향으로 비틀거렸다.")

        nx, ny = p.x + dx, p.y + dy
        if not (0 <= nx < WIDTH and 0 <= ny < HEIGHT):
            self.msg("그쪽으로는 갈 수 없다.")
            return False

        m = self.monster_at(nx, ny)
        if m:
            self.player_attack(m)
            return True

        if not self.tile_walkable(self.dungeon.tiles[ny][nx]):
            self.msg("그쪽으로는 갈 수 없다.")
            return False

        p.x, p.y = nx, ny
        self.trigger_trap_if_any(nx, ny)

        it = self.item_at(nx, ny)
        if it:
            self.msg(f"발밑에 {it.display_name(self)}이(가) 있다. 'g'로 줍는다.")
        else:
            self.msg("이동했다.")
        return True

    def player_attack(self, m: Monster):
        roll = random.randint(1,20) + self.attack_bonus()
        target = 10 + m.defense
        if roll >= target:
            dmg = self.damage_roll()
            m.hp -= dmg
            if m.hp <= 0:
                self.msg(f"{m.name}을(를) 쓰러뜨렸다! ({dmg} 피해)")
                self.gain_xp(m.xp)
            else:
                self.msg(f"{m.name}에게 {dmg} 피해를 입혔다. [{m.hp}/{m.max_hp}]")
        else:
            self.msg(f"{m.name}을(를) 공격했지만 빗나갔다.")

    def gain_xp(self, xp: int):
        p = self.player
        p.xp += xp
        while p.xp >= p.xp_next:
            p.xp -= p.xp_next
            p.level += 1
            p.xp_next = int(p.xp_next * 1.55)
            gain = random.randint(4,8)
            p.max_hp += gain
            p.hp = min(p.max_hp, p.hp + gain)
            p.base_attack += 1 if p.level % 2 == 0 else 0
            self.msg(f"경험이 쌓여 레벨 {p.level}이 되었다! 최대 체력이 {gain} 증가했다.")

    def monster_turns(self):
        d = self.dungeon
        p = self.player

        for m in list(d.monsters):
            if m.hp <= 0:
                continue

            if m.special == "regen":
                m.regen_counter += 1
                if m.regen_counter >= 3:
                    m.regen_counter = 0
                    m.hp = min(m.max_hp, m.hp + 1)

            if m.asleep > 0:
                m.asleep -= 1
                continue
            if m.slowed > 0 and self.turn_serial % 2 == 0:
                m.slowed -= 1
                continue

            dist = max(abs(m.x-p.x), abs(m.y-p.y))

            # 드래곤 브레스: 같은 줄, 시야 확보
            if m.special == "breath" and dist <= 7 and (m.x == p.x or m.y == p.y) and self.line_of_sight(m.x,m.y,p.x,p.y):
                if random.random() < 0.25:
                    dmg = random.randint(5,12)
                    p.hp -= dmg
                    self.msg(f"{m.name}이(가) 불길을 내뿜었다! {dmg} 피해.")
                    continue

            if dist <= 1:
                self.monster_attack(m)
                continue

            # 탐지 거리
            awake = dist <= 9 or random.random() < 0.08
            if not awake:
                continue

            if m.confused > 0:
                m.confused -= 1
                dx, dy = random.choice(list(DIRS_8.values()))
            else:
                dx, dy = sign(p.x-m.x), sign(p.y-m.y)
                # 대각선 / 직선 후보를 섞음
                options = [(dx,dy)]
                if dx: options.append((dx,0))
                if dy: options.append((0,dy))
                random.shuffle(options)
                moved = False
                for mx,my in options:
                    nx,ny = m.x+mx,m.y+my
                    if 0 <= nx < WIDTH and 0 <= ny < HEIGHT and self.tile_walkable(d.tiles[ny][nx]):
                        if not self.monster_at(nx,ny) and (nx,ny)!=(p.x,p.y):
                            m.x,m.y = nx,ny
                            moved = True
                            break
                continue

            nx,ny = m.x+dx,m.y+dy
            if 0 <= nx < WIDTH and 0 <= ny < HEIGHT and self.tile_walkable(d.tiles[ny][nx]) and not self.monster_at(nx,ny):
                if (nx,ny)!=(p.x,p.y):
                    m.x,m.y = nx,ny

    def monster_attack(self, m: Monster):
        p = self.player
        roll = random.randint(1,20) + m.attack
        target = 10 + self.defense_value()
        if roll < target:
            self.msg(f"{m.name}의 공격을 피하거나 막았다.")
            return

        dmg = max(1, random.randint(max(1,m.attack//3), max(2,m.attack//2+2)) - self.defense_value()//4)
        p.hp -= dmg
        self.msg(f"{m.name}에게 {dmg} 피해를 받았다.")

        if m.special and random.random() < 0.22:
            self.apply_monster_special(m)

    def apply_monster_special(self, m: Monster):
        p = self.player
        sp = m.special
        if sp == "drain_str" and p.strength > 3:
            p.strength -= 1
            self.msg("독이 퍼져 힘이 1 감소했다!")
        elif sp == "rust":
            a = self.armor_item()
            if a and a.armor + a.enchant > 1:
                a.enchant -= 1
                self.msg("녹괴물의 접촉으로 갑옷이 부식되었다!")
        elif sp == "steal":
            candidates = [i for i in range(len(p.inventory)) if i not in self.equipped_indices()]
            if candidates:
                idx = random.choice(candidates)
                stolen = p.inventory[idx]
                self.remove_inventory_index(idx)
                self.msg(f"님프가 {stolen.display_name(self)}을(를) 훔쳐 달아났다!")
                # 훔친 뒤 먼 곳으로 순간이동
                x,y = self.random_empty_position(self.dungeon)
                m.x,m.y=x,y
        elif sp == "drain_xp":
            if p.level > 1:
                p.level -= 1
                p.xp = 0
                p.max_hp = max(10, p.max_hp - random.randint(2,5))
                p.hp = min(p.hp, p.max_hp)
                self.msg("망령에게 생명력이 빨려 레벨이 1 감소했다!")
        elif sp == "lifesteal":
            heal = min(4, m.max_hp-m.hp)
            m.hp += heal
            self.msg(f"{m.name}이(가) 피를 빨아 {heal}만큼 회복했다.")
        elif sp == "confuse":
            p.confused = max(p.confused, 6)
            self.msg("악마의 시선을 마주치자 머리가 혼란스러워졌다!")
        # invisible, regen, breath는 다른 위치에서 처리

    # ---------- 턴 / 상태 ----------

    def end_turn(self):
        p = self.player
        p.turns += 1
        self.turn_serial += 1

        # 반지 효과
        ring_effects = p.ring_effects()
        hunger_cost = 1 + (1 if "굶주림" in ring_effects else 0)
        p.hunger -= hunger_cost

        if "재생" in ring_effects and p.turns % 8 == 0 and p.hp < p.max_hp:
            p.hp += 1

        if "탐색" in ring_effects and random.random() < 0.35:
            self.search(silent=True)

        if p.confused > 0: p.confused -= 1
        if p.blind > 0: p.blind -= 1
        if p.haste > 0: p.haste -= 1
        if p.detect_monsters > 0: p.detect_monsters -= 1

        # 신속 중에는 몬스터가 절반 빈도로 행동
        if not (p.haste > 0 and self.turn_serial % 2 == 0):
            self.monster_turns()

        # 굶주림
        if p.hunger <= 0:
            p.hp -= 1
            self.msg("굶주림으로 체력이 줄어든다!")
        elif p.hunger == 150:
            self.msg("굶주려서 손이 떨린다.")
        elif p.hunger == 400:
            self.msg("배가 많이 고프다.")

        self.update_seen()

        if p.hp <= 0:
            self.die("던전에서 목숨을 잃었다.")

    def die(self, reason: str):
        self.dead_reason = reason
        self.running = False
        self.won = False
        self.msg(reason)

    # ---------- 함정 / 탐색 ----------

    def trigger_trap_if_any(self, x: int, y: int):
        t = self.trap_at(x,y)
        if not t or t.triggered:
            return
        t.revealed = True
        t.triggered = True
        p = self.player
        self.msg(f"함정! {t.kind}에 걸렸다.")

        if t.kind == "구덩이":
            dmg = random.randint(2,7)
            p.hp -= dmg
            self.msg(f"구덩이에 떨어져 {dmg} 피해를 입었다.")
        elif t.kind == "곰덫":
            p.held = random.randint(2,5)
            self.msg("다리가 덫에 붙잡혔다.")
        elif t.kind == "수면가스":
            # 수면은 몬스터가 여러 번 행동하도록 단순 구현
            for _ in range(random.randint(2,4)):
                self.monster_turns()
            self.msg("수면가스 때문에 정신을 잃었다가 깨어났다.")
        elif t.kind == "순간이동":
            nx,ny = self.random_empty_position(self.dungeon)
            p.x,p.y = nx,ny
            self.msg("순간이동 함정이 당신을 다른 곳으로 날려버렸다.")
        elif t.kind == "독침":
            dmg = random.randint(2,5)
            p.hp -= dmg
            if p.strength > 3:
                p.strength -= 1
            self.msg(f"독침에 맞아 {dmg} 피해, 힘이 1 감소했다.")
        elif t.kind == "함정문":
            if self.depth < MAX_DEPTH and not p.has_amulet:
                self.enter_level(self.depth+1, "down")
                self.msg(f"함정문으로 지하 {self.depth}층까지 떨어졌다!")

    def search(self, silent: bool=False) -> bool:
        found = []
        px,py = self.player.x,self.player.y
        for y in range(max(0,py-1), min(HEIGHT,py+2)):
            for x in range(max(0,px-1), min(WIDTH,px+2)):
                tile = self.dungeon.tiles[y][x]
                if tile in (SECRET_H, SECRET_V) and random.random() < 0.55:
                    self.dungeon.tiles[y][x] = DOOR
                    found.append("비밀문")
                tr = self.trap_at(x,y)
                if tr and not tr.revealed and random.random() < 0.55:
                    tr.revealed = True
                    found.append("함정")
        if found and not silent:
            self.msg("탐색 중 " + ", ".join(found) + "을(를) 발견했다!")
        elif not found and not silent:
            self.msg("주변을 자세히 살폈지만 특별한 것은 찾지 못했다.")
        return True

    # ---------- 줍기 / 인벤토리 ----------

    def pickup(self) -> bool:
        it = self.item_at(self.player.x,self.player.y)
        if not it:
            self.msg("여기에는 주울 것이 없다.")
            return False
        if it.kind == "gold":
            self.player.gold += it.quantity
            self.dungeon.items.remove(it)
            self.msg(f"금화 {it.quantity}개를 주웠다.")
            return True
        if len(self.player.inventory) >= 26:
            self.msg("가방이 가득 찼다.")
            return False
        if it.kind == "amulet":
            self.player.has_amulet = True
            self.dungeon.items.remove(it)
            self.msg("옌더의 부적을 손에 넣었다! 이제 1층으로 돌아가 지상으로 탈출하라.")
            return True
        self.dungeon.items.remove(it)
        it.x=it.y=-1
        self.player.inventory.append(it)
        self.msg(f"{it.display_name(self)}을(를) 주웠다.")
        return True

    def equipped_indices(self) -> Set[int]:
        return {i for i in (self.player.weapon,self.player.armor,self.player.ring_left,self.player.ring_right) if i is not None}

    def remove_inventory_index(self, idx: int):
        # 장착 인덱스를 보정하면서 아이템 제거
        slots = ["weapon","armor","ring_left","ring_right"]
        for slot in slots:
            val = getattr(self.player, slot)
            if val == idx:
                setattr(self.player, slot, None)
            elif val is not None and val > idx:
                setattr(self.player, slot, val-1)
        self.player.inventory.pop(idx)

    def inventory_lines(self, reveal_all: bool=False) -> List[str]:
        lines=[]
        eq = self.equipped_indices()
        for i,it in enumerate(self.player.inventory):
            letter = chr(ord('a')+i)
            marks=[]
            if self.player.weapon==i: marks.append("무기")
            if self.player.armor==i: marks.append("갑옷")
            if self.player.ring_left==i: marks.append("왼손")
            if self.player.ring_right==i: marks.append("오른손")
            suffix = " ["+", ".join(marks)+"]" if marks else ""
            lines.append(f"{letter}) {it.display_name(self, identified=reveal_all)}{suffix}")
        return lines

    def choose_inventory(self, prompt: str, kinds: Optional[Set[str]]=None) -> Optional[int]:
        clear_screen()
        print(prompt)
        print("="*64)
        valid=[]
        for i,it in enumerate(self.player.inventory):
            if kinds is None or it.kind in kinds:
                valid.append(i)
                letter=chr(ord('a')+i)
                print(f"{letter}) {it.display_name(self)}")
        if not valid:
            input("\n해당 아이템이 없다. Enter...")
            return None
        ans=input("\n선택 (Enter=취소): ").strip().lower()
        if not ans:
            return None
        idx=ord(ans[0])-ord('a')
        if idx not in valid:
            return None
        return idx

    # ---------- 장비 ----------

    def equip(self) -> bool:
        idx=self.choose_inventory("장착할 무기/갑옷/반지를 선택", {"weapon","armor","ring"})
        if idx is None:
            return False
        it=self.player.inventory[idx]
        if it.kind=="weapon":
            if self.player.weapon is not None:
                old=self.player.inventory[self.player.weapon]
                if old.cursed:
                    self.msg("현재 무기가 저주받아 손에서 떨어지지 않는다!")
                    return False
            self.player.weapon=idx
            self.msg(f"{it.display_name(self)}을(를) 무기로 들었다.")
        elif it.kind=="armor":
            if self.player.armor is not None:
                old=self.player.inventory[self.player.armor]
                if old.cursed:
                    self.msg("현재 갑옷이 저주받아 벗을 수 없다!")
                    return False
            self.player.armor=idx
            self.msg(f"{it.display_name(self)}을(를) 착용했다.")
        elif it.kind=="ring":
            if self.player.ring_left is None:
                self.player.ring_left=idx
                side="왼손"
            elif self.player.ring_right is None:
                self.player.ring_right=idx
                side="오른손"
            else:
                self.msg("이미 양손에 반지를 끼고 있다. 먼저 하나를 벗어야 한다.")
                return False
            self.msg(f"{it.display_name(self)}을(를) {side}에 꼈다.")
        return True

    def remove_equipment(self) -> bool:
        options=[]
        if self.player.weapon is not None: options.append(("w","무기",self.player.weapon))
        if self.player.armor is not None: options.append(("a","갑옷",self.player.armor))
        if self.player.ring_left is not None: options.append(("l","왼손 반지",self.player.ring_left))
        if self.player.ring_right is not None: options.append(("r","오른손 반지",self.player.ring_right))
        clear_screen()
        print("벗을 장비")
        for key,label,idx in options:
            print(f"{key}) {label}: {self.player.inventory[idx].display_name(self)}")
        ans=input("선택 (Enter=취소): ").strip().lower()
        row=next((o for o in options if o[0]==ans),None)
        if not row:
            return False
        _,label,idx=row
        it=self.player.inventory[idx]
        if it.cursed:
            self.msg(f"{it.display_name(self,True)}은(는) 저주받아 벗을 수 없다!")
            return False
        if label=="무기": self.player.weapon=None
        elif label=="갑옷": self.player.armor=None
        elif label=="왼손 반지": self.player.ring_left=None
        else: self.player.ring_right=None
        self.msg(f"{it.display_name(self)}을(를) 벗었다.")
        return True

    # ---------- 아이템 사용 ----------

    def use_item(self) -> bool:
        idx=self.choose_inventory("사용할 아이템을 선택", {"food","potion","scroll","wand"})
        if idx is None:
            return False
        it=self.player.inventory[idx]

        if it.kind=="food":
            self.player.hunger=min(1400,self.player.hunger+700)
            self.remove_inventory_index(idx)
            self.msg("식량을 먹었다. 배가 든든해졌다.")
            return True
        if it.kind=="potion":
            self.apply_potion(it)
            self.known["potion"].add(it.effect)
            self.remove_inventory_index(idx)
            return True
        if it.kind=="scroll":
            consumed=self.apply_scroll(it)
            if consumed:
                self.known["scroll"].add(it.effect)
                self.remove_inventory_index(idx)
            return consumed
        if it.kind=="wand":
            return self.zap_wand(idx)
        return False

    def apply_potion(self,it: Item):
        p=self.player
        ef=it.effect
        if ef=="회복":
            heal=random.randint(8,16)
            p.hp=min(p.max_hp,p.hp+heal)
            self.msg(f"상처가 아물며 체력이 {heal} 회복되었다.")
        elif ef=="대회복":
            heal=random.randint(16,28)
            p.max_hp += 1
            p.hp=min(p.max_hp,p.hp+heal)
            self.msg(f"온몸에 생명력이 넘친다. 체력이 {heal} 회복되고 최대 체력이 1 증가했다.")
        elif ef=="독":
            dmg=random.randint(5,10)
            p.hp-=dmg
            if p.strength>3: p.strength-=1
            self.msg(f"독이었다! {dmg} 피해를 받고 힘이 1 감소했다.")
        elif ef=="힘증가":
            p.max_strength+=1
            p.strength+=1
            self.msg("근육에 힘이 솟는다. 힘이 영구적으로 1 증가했다.")
        elif ef=="힘회복":
            p.strength=p.max_strength
            self.msg("약해졌던 힘이 완전히 돌아왔다.")
        elif ef=="신속":
            p.haste=max(p.haste,25)
            self.msg("주변이 느리게 보인다. 몸이 빨라졌다.")
        elif ef=="혼란":
            p.confused=max(p.confused,12)
            self.msg("세상이 빙글빙글 돈다.")
        elif ef=="괴물감지":
            p.detect_monsters=max(p.detect_monsters,35)
            self.msg("던전 안 생명체의 기척이 머릿속에 느껴진다.")

    def apply_scroll(self,it: Item) -> bool:
        ef=it.effect
        if ef=="식별":
            idx=self.choose_inventory("정체를 완전히 밝힐 아이템을 선택")
            if idx is None:
                return False
            target=self.player.inventory[idx]
            if target.kind in self.known:
                self.known[target.kind].add(target.effect)
            self.msg(f"{target.display_name(self,True)}의 정체를 알아냈다.")
        elif ef=="지도":
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    if self.dungeon.tiles[y][x] != VOID:
                        self.dungeon.seen.add((x,y))
            self.msg("던전의 구조가 머릿속에 펼쳐졌다.")
        elif ef=="무기강화":
            w=self.weapon_item()
            if not w:
                self.msg("강화할 무기를 들고 있지 않다.")
            else:
                w.enchant+=1; w.cursed=False
                self.msg("무기가 푸른빛을 내며 더욱 날카로워졌다.")
        elif ef=="갑옷강화":
            a=self.armor_item()
            if not a:
                self.msg("강화할 갑옷을 입고 있지 않다.")
            else:
                a.enchant+=1; a.cursed=False
                self.msg("갑옷이 은은하게 빛나며 더욱 단단해졌다.")
        elif ef=="저주해제":
            for obj in self.player.inventory:
                obj.cursed=False
            self.msg("장비에 얽힌 사악한 기운이 사라졌다.")
        elif ef=="순간이동":
            x,y=self.random_empty_position(self.dungeon)
            self.player.x,self.player.y=x,y
            self.msg("공간이 뒤틀리며 다른 장소로 이동했다.")
        elif ef=="공포":
            for m in self.dungeon.monsters:
                if max(abs(m.x-self.player.x),abs(m.y-self.player.y))<=6:
                    m.confused=max(m.confused,8)
            self.msg("두루마리에서 섬뜩한 울림이 퍼져 괴물들이 우왕좌왕한다.")
        elif ef=="괴물혼란":
            for m in self.dungeon.monsters:
                if max(abs(m.x-self.player.x),abs(m.y-self.player.y))<=8:
                    m.confused=max(m.confused,12)
            self.msg("주변 괴물들의 정신이 흐트러졌다.")
        return True

    def read_direction(self) -> Optional[Tuple[int,int]]:
        ans=input("방향(hjkl/yubn 또는 숫자키): ").strip().lower()
        return DIRS_8.get(ans)

    def zap_wand(self, idx: Optional[int]=None) -> bool:
        if idx is None:
            idx=self.choose_inventory("사용할 지팡이를 선택", {"wand"})
            if idx is None: return False
        it=self.player.inventory[idx]
        if it.charges<=0:
            self.msg("지팡이는 아무 반응도 하지 않는다.")
            return True
        direction=self.read_direction()
        if not direction:
            self.msg("방향을 취소했다.")
            return False
        it.charges-=1
        self.known["wand"].add(it.effect)
        dx,dy=direction
        target=self.first_monster_in_line(dx,dy,9)
        ef=it.effect

        if ef=="빛":
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    if max(abs(x-self.player.x),abs(y-self.player.y))<=10:
                        self.dungeon.seen.add((x,y))
            self.msg("지팡이 끝에서 밝은 빛이 터졌다.")
            return True

        if not target:
            self.msg("지팡이의 힘이 허공으로 사라졌다.")
            return True

        if ef=="마법탄":
            dmg=random.randint(6,12); target.hp-=dmg
            self.msg(f"마법탄이 {target.name}에게 {dmg} 피해를 입혔다.")
        elif ef=="화염":
            dmg=random.randint(10,18); target.hp-=dmg
            self.msg(f"불길이 {target.name}을(를) 휩싸며 {dmg} 피해.")
        elif ef=="냉기":
            dmg=random.randint(7,14); target.hp-=dmg; target.slowed=max(target.slowed,8)
            self.msg(f"{target.name}이(가) 얼어붙어 {dmg} 피해를 받고 느려졌다.")
        elif ef=="순간이동":
            x,y=self.random_empty_position(self.dungeon); target.x,target.y=x,y
            self.msg(f"{target.name}이(가) 사라져 다른 곳으로 이동했다.")
        elif ef=="둔화":
            target.slowed=max(target.slowed,16)
            self.msg(f"{target.name}의 움직임이 둔해졌다.")
        elif ef=="변신":
            x,y=target.x,target.y
            new=self.make_monster(max(1,self.depth+random.randint(-3,3)),x,y)
            self.dungeon.monsters.remove(target)
            self.dungeon.monsters.append(new)
            self.msg(f"{target.name}이(가) {new.name}(으)로 변해버렸다!")
            return True
        elif ef=="생명흡수":
            dmg=random.randint(5,12); target.hp-=dmg
            self.player.hp=min(self.player.max_hp,self.player.hp+dmg//2)
            self.msg(f"{target.name}에게서 생명력을 {dmg}만큼 빼앗았다.")
        if target.hp<=0:
            self.msg(f"{target.name}이(가) 쓰러졌다.")
            self.gain_xp(target.xp)
        return True

    def first_monster_in_line(self,dx,dy,max_range) -> Optional[Monster]:
        x,y=self.player.x,self.player.y
        for _ in range(max_range):
            x+=dx; y+=dy
            if not (0<=x<WIDTH and 0<=y<HEIGHT): break
            if self.tile_opaque(self.dungeon.tiles[y][x]): break
            m=self.monster_at(x,y)
            if m: return m
        return None

    # ---------- 던지기 ----------

    def throw_item(self) -> bool:
        idx=self.choose_inventory("던질 아이템을 선택")
        if idx is None: return False
        if idx in self.equipped_indices():
            self.msg("장착 중인 아이템은 먼저 벗어야 한다.")
            return False
        direction=self.read_direction()
        if not direction: return False
        dx,dy=direction
        it=self.player.inventory[idx]
        self.remove_inventory_index(idx)

        x,y=self.player.x,self.player.y
        last=(x,y)
        hit=None
        for _ in range(7):
            nx,ny=x+dx,y+dy
            if not (0<=nx<WIDTH and 0<=ny<HEIGHT) or not self.tile_walkable(self.dungeon.tiles[ny][nx]):
                break
            x,y=nx,ny; last=(x,y)
            m=self.monster_at(x,y)
            if m:
                hit=m; break
        if hit:
            dmg=random.randint(1,3)
            if it.kind=="weapon":
                dmg=roll_dice(max(1,it.dice_n),max(2,it.dice_sides))+it.enchant
            hit.hp-=max(1,dmg)
            self.msg(f"{it.display_name(self)}을(를) 던져 {hit.name}에게 {max(1,dmg)} 피해.")
            if hit.hp<=0:
                self.gain_xp(hit.xp)
                self.msg(f"{hit.name}이(가) 쓰러졌다.")
        it.x,it.y=last
        self.dungeon.items.append(it)
        return True

    # ---------- 표시 ----------

    def hunger_text(self):
        h=self.player.hunger
        if h>900: return "든든함"
        if h>500: return "보통"
        if h>200: return "배고픔"
        if h>0: return "굶주림!"
        return "아사 직전"

    def render(self):
        clear_screen()
        vis=self.visible_cells()
        self.dungeon.seen |= vis

        canvas=[[" " for _ in range(WIDTH)] for _ in range(HEIGHT)]
        for y in range(HEIGHT):
            for x in range(WIDTH):
                if (x,y) in self.dungeon.seen:
                    canvas[y][x]=self.tile_display(self.dungeon.tiles[y][x])

        # 드러난 함정
        for t in self.dungeon.traps:
            if t.revealed and (t.x,t.y) in self.dungeon.seen:
                canvas[t.y][t.x]="^"

        # 아이템은 현재 시야에서만
        for it in self.dungeon.items:
            if (it.x,it.y) in vis:
                canvas[it.y][it.x]=it.char

        # 몬스터
        for m in self.dungeon.monsters:
            if m.hp<=0: continue
            visible=(m.x,m.y) in vis
            if self.player.detect_monsters>0:
                visible=True
            if m.special=="invisible" and self.player.detect_monsters<=0:
                visible = visible and max(abs(m.x-self.player.x),abs(m.y-self.player.y))<=1
            if visible:
                canvas[m.y][m.x]=m.char

        canvas[self.player.y][self.player.x]="@"

        title=f"한국어 Rogue 2.0 | 지하 {self.depth}층"
        if self.player.has_amulet: title+=" | 옌더의 부적 보유"
        print(title.center(WIDTH))
        print("="*WIDTH)
        for row in canvas:
            print("".join(row))
        print("="*WIDTH)
        print(
            f"HP {self.player.hp}/{self.player.max_hp}  "
            f"Lv {self.player.level} XP {self.player.xp}/{self.player.xp_next}  "
            f"힘 {self.player.strength}/{self.player.max_strength}  "
            f"공격보정 {self.attack_bonus():+d} 방어 {self.defense_value()}  "
            f"금 {self.player.gold}"
        )
        states=[]
        if self.player.confused>0: states.append("혼란")
        if self.player.blind>0: states.append("실명")
        if self.player.haste>0: states.append("신속")
        if self.player.held>0: states.append("속박")
        if self.player.detect_monsters>0: states.append("괴물감지")
        print(f"배고픔: {self.hunger_text()} | 상태: {', '.join(states) if states else '정상'}")
        print("-"*WIDTH)
        print(self.last_message)

    def show_inventory(self):
        clear_screen()
        print("=== 인벤토리 ===")
        lines=self.inventory_lines()
        print("\n".join(lines) if lines else "(비어 있음)")
        print(f"\n금화: {self.player.gold}")
        input("\nEnter...")

    def show_status(self):
        clear_screen()
        p=self.player
        print("=== 상태 ===")
        print(f"위치: 지하 {self.depth}층")
        print(f"체력: {p.hp}/{p.max_hp}")
        print(f"레벨: {p.level}   경험치: {p.xp}/{p.xp_next}")
        print(f"힘: {p.strength}/{p.max_strength}")
        print(f"공격 보정: {self.attack_bonus():+d}")
        print(f"방어: {self.defense_value()}")
        print(f"배고픔: {self.hunger_text()} ({p.hunger})")
        print(f"금화: {p.gold}")
        print(f"턴 수: {p.turns}")
        print(f"옌더의 부적: {'있음' if p.has_amulet else '없음'}")
        print("\n장비:")
        print(" 무기:", self.weapon_item().display_name(self,True) if self.weapon_item() else "없음")
        print(" 갑옷:", self.armor_item().display_name(self,True) if self.armor_item() else "없음")
        for label,idx in (("왼손 반지",p.ring_left),("오른손 반지",p.ring_right)):
            print(f" {label}:", p.inventory[idx].display_name(self,True) if idx is not None else "없음")
        input("\nEnter...")

    def show_log(self):
        clear_screen()
        print("=== 최근 메시지 ===")
        for line in self.message_log[-30:]:
            print("•",line)
        input("\nEnter...")

    def show_help(self):
        clear_screen()
        print(r"""
================ 한국어 Rogue 2.0 도움말 ================

목표
  26층에서 ',' 옌더의 부적을 찾아 주운 뒤,
  '<' 위 계단을 통해 1층까지 되돌아와 지상으로 탈출한다.
  부적을 얻기 전에는 위층으로 돌아갈 수 없다.

이동
  h j k l     왼쪽 / 아래 / 위 / 오른쪽
  y u b n     대각선
  w a s d     위 / 왼쪽 / 아래 / 오른쪽
  7 8 9
  4   6       숫자 방향키 입력도 지원
  1 2 3

  숫자+이동키 : 반복 이동. 예) 10l = 오른쪽으로 최대 10턴 이동

행동
  g           줍기
  x 또는 search   주변 탐색(비밀문/숨겨진 함정)
  i           인벤토리
  e           장비 착용
  r           장비 벗기
  use         물약/두루마리/식량/지팡이 사용
  z           지팡이 발사
  t           아이템 던지기
  > / <       아래층 / 위층
  status      상세 상태창
  log         최근 메시지
  save        저장 후 종료
  quit        저장하지 않고 종료
  ?           도움말

지도 기호
  @ 플레이어    . 방 바닥      # 복도
  + 문          ^ 발견된 함정  > 아래 계단
  < 위 계단     $ 금화         % 식량
  ! 물약        ? 두루마리     / 지팡이
  = 반지        ) 무기         ] 갑옷
  , 옌더의 부적

중요 규칙
  - 물약/두루마리/지팡이/반지는 새 게임마다 외형과 효과가 다시 섞인다.
  - 정체를 알아낸 종류는 이후 이름이 표시된다.
  - 저주받은 장비는 저주를 풀기 전까지 벗을 수 없다.
  - 어두운 방과 미로에서는 시야가 짧다.
  - 비밀문과 숨은 함정은 탐색으로 찾아낼 수 있다.
  - 배고픔이 0이 되면 매 턴 체력을 잃는다.
  - 죽으면 그 판은 끝이다.

저장
  'save'는 게임을 저장하고 즉시 종료한다.
  다음 실행에서 그 파일을 복원하면 저장파일은 즉시 삭제된다.
  즉, 저장은 체크포인트가 아니라 '게임을 나중에 이어 하기' 위한 것이다.
===========================================================
""")
        input("Enter...")

    # ---------- 저장 ----------

    def save_and_quit(self):
        try:
            with open(SAVE_PATH,"wb") as f:
                pickle.dump(self,f,pickle.HIGHEST_PROTOCOL)
            self.msg(f"게임을 저장했다: {SAVE_PATH.name}")
            self.running=False
        except Exception as e:
            self.msg(f"저장 실패: {e}")

    @staticmethod
    def load_once(path: Path) -> "Game":
        with open(path,"rb") as f:
            game=pickle.load(f)
        # 복원과 동시에 파일 삭제
        path.unlink(missing_ok=True)
        game.running=True
        game.msg("저장된 모험을 복원했다. 이 저장파일은 이제 소멸했다.")
        return game

    # ---------- 점수 / 종료 ----------

    def score(self) -> int:
        base=self.player.gold + self.player.level*100 + max(0,self.depth-1)*50
        if self.player.has_amulet: base += 1500
        if self.won: base += 5000
        return base

    def tombstone(self):
        clear_screen()
        if self.won:
            print(r"""
             __________________________
            /                          \
           /        지상 귀환 성공       \
          /______________________________\
              옌더의 부적을 되찾았다
""")
            print(f"레벨 {self.player.level} | 금화 {self.player.gold} | 점수 {self.score()}")
        else:
            print(r"""
                 _____________
                /             \
               /      R.I.P.    \
              /_________________\
              |                 |
              |   이름 없는 모험가  |
              |                 |
              |    던전에서 잠들다   |
              |_________________|
""")
            print(self.dead_reason or "모험을 끝냈다.")
            print(f"도달 층 {self.depth} | 레벨 {self.player.level} | 금화 {self.player.gold} | 점수 {self.score()}")

    # ---------- 명령 ----------

    def run_command(self, raw: str):
        cmd=raw.strip().lower()
        if not cmd:
            return

        # 반복 이동: 10l
        digits=""
        rest=cmd
        while rest and rest[0].isdigit():
            digits+=rest[0]; rest=rest[1:]
        if digits and rest in DIRS_8:
            count=min(99,int(digits))
            for _ in range(count):
                if not self.running: break
                old=(self.player.x,self.player.y)
                consumed=self.attempt_move(*DIRS_8[rest])
                if not consumed or (self.player.x,self.player.y)==old:
                    break
                self.end_turn()
                if self.item_at(self.player.x,self.player.y):
                    break
                if any(max(abs(m.x-self.player.x),abs(m.y-self.player.y))<=1 for m in self.dungeon.monsters if m.hp>0):
                    break
            return

        if cmd in DIRS_8:
            if self.attempt_move(*DIRS_8[cmd]):
                self.end_turn()
        elif cmd=="g":
            if self.pickup(): self.end_turn()
        elif cmd in ("x","search"):
            self.search()
            self.end_turn()
        elif cmd=="i":
            self.show_inventory()
        elif cmd=="e":
            if self.equip(): self.end_turn()
        elif cmd=="r":
            if self.remove_equipment(): self.end_turn()
        elif cmd=="use":
            if self.use_item(): self.end_turn()
        elif cmd=="z":
            if self.zap_wand(): self.end_turn()
        elif cmd=="t":
            if self.throw_item(): self.end_turn()
        elif cmd==">":
            if self.descend(): self.end_turn()
        elif cmd=="<":
            if self.ascend() and self.running: self.end_turn()
        elif cmd=="status":
            self.show_status()
        elif cmd=="log":
            self.show_log()
        elif cmd=="save":
            self.save_and_quit()
        elif cmd=="quit":
            ans=input("저장하지 않고 정말 종료할까? (y/N): ").strip().lower()
            if ans=="y":
                self.running=False
                self.dead_reason="모험을 중단했다."
        elif cmd in ("?","help"):
            self.show_help()
        else:
            self.msg("알 수 없는 명령이다. '?'를 입력하면 도움말을 볼 수 있다.")

    def run(self):
        while self.running:
            self.render()
            raw=input("\n명령 > ")
            self.run_command(raw)
        self.tombstone()


def connectivity_check(d: Dungeon, start: Tuple[int,int], goal: Tuple[int,int]) -> bool:
    q=[start]
    seen={start}
    while q:
        x,y=q.pop()
        if (x,y)==goal:
            return True
        for dx,dy in DIRS_8.values():
            nx,ny=x+dx,y+dy
            if not (0<=nx<WIDTH and 0<=ny<HEIGHT): continue
            # 테스트에서는 비밀문도 검색으로 열 수 있다고 보고 통과 가능 처리
            tile=d.tiles[ny][nx]
            if tile in (FLOOR,CORRIDOR,DOOR,STAIRS_UP,STAIRS_DOWN,SECRET_H,SECRET_V) and (nx,ny) not in seen:
                seen.add((nx,ny)); q.append((nx,ny))
    return False


def self_test(iterations: int=100):
    random.seed(12345)
    for depth in (1,5,10,20,26):
        for _ in range(iterations):
            g=Game()
            d=g.generate_level(depth)
            assert connectivity_check(d,d.up_pos,d.down_pos), f"연결 실패 depth={depth}"
            assert len(d.rooms)>=2
            assert all(len(row)==WIDTH for row in d.tiles)
            if depth==26:
                assert any(i.kind=="amulet" for i in d.items)
    # 저장/복원 직렬화 테스트
    g=Game()
    data=pickle.dumps(g,pickle.HIGHEST_PROTOCOL)
    g2=pickle.loads(data)
    assert g2.depth==1 and g2.player.hp==g.player.hp
    return True


def main():
    # --test 실행 시 자동검사만 수행
    if len(sys.argv)>1 and sys.argv[1]=="--test":
        self_test(80)
        print("SELF TEST OK")
        return

    clear_screen()
    print("한국어 Rogue 2.0")
    print("="*40)

    if SAVE_PATH.exists():
        ans=input("저장된 모험이 있다. 복원할까? (Y/n): ").strip().lower()
        if ans in ("","y","yes"):
            try:
                game=Game.load_once(SAVE_PATH)
            except Exception as e:
                print("복원 실패:",e)
                input("Enter...")
                game=Game()
        else:
            ans2=input("기존 저장을 삭제하고 새 게임을 시작할까? (y/N): ").strip().lower()
            if ans2=="y":
                SAVE_PATH.unlink(missing_ok=True)
                game=Game()
            else:
                print("종료한다.")
                return
    else:
        game=Game()

    game.run()


if __name__=="__main__":
    main()
