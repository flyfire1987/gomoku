#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

BROKEN = 0


def broken(name, cond, detail=''):
    global BROKEN
    if cond:
        BROKEN += 1
        print('  [缺陷已证实] ' + name + ('  -> ' + detail if detail else ''))
    else:
        print('  [未证实] ' + name + ('  -> ' + detail if detail else ''))


import rooms
import engine as e


class FakeSio:
    def __init__(self):
        self.emits = []

    async def emit(self, event, data=None, to=None, namespace=None):
        self.emits.append((event, data, to))

    def clear(self):
        self.emits = []


fake = FakeSio()
rooms.sio = fake


print('=== 1. 对方离线时请求悔棋 -> pending_undo 不清除 -> 整局永久冻结 ===')
room = rooms._new_room('1234', 'sid_host', '房主')
room['guest_sid'] = 'sid_guest'
room['guest_name'] = '客人'
room['guest_connected'] = False
room['status'] = 'PLAYING'
room['history'] = [(0, 0, e.BLACK), (1, 0, e.WHITE)]
room['board'][0][0] = e.BLACK
room['board'][0][1] = e.WHITE
rooms.ROOMS['1234'] = room

fake.clear()
asyncio.run(rooms.undo_request('sid_host', {}))
locked = room['pending_undo']
broken('对方离线, undo_request 已返回错误, 但 pending_undo 仍被置位',
       locked is not None,
       'pending_undo=%s emitted=%s' % (locked, [ev[0] for ev in fake.emits]))

fake.clear()
asyncio.run(rooms.move('sid_host', {'x': 5, 'y': 5}))
frozen = any(ev[0] == 'move_error' and '未处理的请求' in str(ev[1]) for ev in fake.emits)
broken('随后任何落子都被 pending_undo 挡住 -> 整局无法继续',
       frozen,
       'move emits=%s' % [(ev[0], ev[1]) for ev in fake.emits])

print('')
print('=== 2. 断线后房间停在 PLAYING, 不被 TTL 回收 (文档已记为已知问题) ===')
room2 = rooms._new_room('5678', 'sid_h2', '房主')
room2['guest_sid'] = 'sid_g2'
room2['guest_connected'] = True
room2['status'] = 'PLAYING'
rooms.ROOMS['5678'] = room2
asyncio.run(rooms.disconnect('sid_g2'))
still = room2['status']
src_txt = open(os.path.join(HERE, 'rooms.py'), encoding='utf-8').read()
broken('客人断线后房间仍 PLAYING, TTL 只清 WAITING',
       still == 'PLAYING',
       'status=%s' % still)
print('    文档 gomoku.md 已知问题 #6 已记录 -> 属设计取舍, 非新缺陷')

print('')
print('=== 3. 轮到 guest 时可正常落子 (排除用例误判) ===')
room3 = rooms._new_room('9999', 'sid_h3', '房主')
room3['guest_sid'] = 'sid_g3'
room3['guest_connected'] = True
room3['status'] = 'PLAYING'
room3['current_turn'] = e.WHITE
rooms.ROOMS['9999'] = room3
fake.clear()
asyncio.run(rooms.move('sid_g3', {'x': 2, 'y': 2}))
ok_moves = [ev for ev in fake.emits if ev[0] == 'move_done']
broken('guest 轮到时落子被拒 (用例误判排查, 应为 0 个缺陷)',
       len(ok_moves) == 0,
       'guest move broadcast=%d (move_done 会分别发给双方)' % len(ok_moves))

print('')
print('=== 4. 落子越界判定硬编码 15 而非 BOARD_SIZE ===')
src_txt2 = open(os.path.join(HERE, 'rooms.py'), encoding='utf-8').read()
hardcoded = '0 <= x < 15 and 0 <= y < 15' in src_txt2
broken('move() 里硬编码 15, 与 e.BOARD_SIZE 解耦',
       hardcoded,
       'BOARD_SIZE=%s 但校验写死 15' % e.BOARD_SIZE)

print('')
print('=== 已证实缺陷数 = %d ===' % BROKEN)
sys.exit(1 if BROKEN else 0)
