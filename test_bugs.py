#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# gomoku 回归测试 (2026-12-17 由"缺陷复现"反转为"验证修复后行为正确")
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

FAILED = 0


def check(name, cond, detail=''):
    global FAILED
    if cond:
        print('  [PASS] ' + name + ('  -> ' + detail if detail else ''))
    else:
        FAILED += 1
        print('  [FAIL] ' + name + ('  -> ' + detail if detail else ''))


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


print('=== 1. 对方离线时请求悔棋 -> 不应留下悬空 pending_undo ===')
room = rooms._new_room('1234', 'sid_host', '房主')
room['guest_sid'] = 'sid_guest'
room['guest_name'] = '客人'
room['guest_connected'] = False
room['status'] = 'PLAYING'
room['current_turn'] = e.BLACK
room['history'] = [(0, 0, e.BLACK), (1, 0, e.WHITE)]
room['board'][0][0] = e.BLACK
room['board'][0][1] = e.WHITE
rooms.ROOMS['1234'] = room

fake.clear()
asyncio.run(rooms.undo_request('sid_host', {}))
check('对方离线时 pending_undo 被清空 (不残留)',
      room['pending_undo'] is None,
      'pending_undo=%s' % room['pending_undo'])
check('对方离线时给请求方回了 undo_error',
      any(ev[0] == 'undo_error' for ev in fake.emits),
      'emits=%s' % [ev[0] for ev in fake.emits])
check('对方离线时没有给离线方发 undo_requested',
      not any(ev[0] == 'undo_requested' for ev in fake.emits),
      'emits=%s' % [ev[0] for ev in fake.emits])

print('')
print('=== 2. 上述情况下落子必须放行 (修复前被"有未处理的请求"永久挡住) ===')
fake.clear()
asyncio.run(rooms.move('sid_host', {'x': 5, 'y': 5}))
blocked = any(ev[0] == 'move_error' and '未处理的请求' in str(ev[1]) for ev in fake.emits)
check('落子未被 pending 请求拦截', not blocked,
      'move emits=%s' % [(ev[0], ev[1]) for ev in fake.emits])
check('落子成功并广播 move_done',
      any(ev[0] == 'move_done' for ev in fake.emits),
      'emits=%s' % [ev[0] for ev in fake.emits])

print('')
print('=== 3. 对方离线时请求重开 -> 不应留下悬空 pending_restart ===')
room_r = rooms._new_room('2468', 'sid_host2', '房主')
room_r['guest_sid'] = 'sid_guest2'
room_r['guest_connected'] = False
room_r['status'] = 'FINISHED'
rooms.ROOMS['2468'] = room_r

fake.clear()
asyncio.run(rooms.restart_request('sid_host2', {}))
check('对方离线时 pending_restart 被清空',
      room_r['pending_restart'] is None,
      'pending_restart=%s' % room_r['pending_restart'])

print('')
print('=== 4. 有人掉线 -> 清除无人应答的 pending_undo ===')
room_d = rooms._new_room('1357', 'sid_host3', '房主')
room_d['guest_sid'] = 'sid_guest3'
room_d['guest_connected'] = True
room_d['host_connected'] = True
room_d['status'] = 'PLAYING'
room_d['pending_undo'] = e.BLACK
rooms.ROOMS['1357'] = room_d

asyncio.run(rooms.disconnect('sid_guest3'))
check('掉线后 pending_undo 被清除',
      room_d['pending_undo'] is None,
      'pending_undo=%s' % room_d['pending_undo'])

print('')
print('=== 5. 落子越界判定使用 e.BOARD_SIZE (不再硬编码 15) ===')
src_txt = open(os.path.join(HERE, 'rooms.py'), encoding='utf-8').read()
check('move() 不再硬编码 15',
      '0 <= x < 15 and 0 <= y < 15' not in src_txt,
      'BOARD_SIZE=%s' % e.BOARD_SIZE)
check('move() 使用 e.BOARD_SIZE',
      '0 <= x < e.BOARD_SIZE and 0 <= y < e.BOARD_SIZE' in src_txt,
      '')

print('')
print('=== 6. 轮到 guest 时可正常落子 (回归保护) ===')
room3 = rooms._new_room('9999', 'sid_h3', '房主')
room3['guest_sid'] = 'sid_g3'
room3['guest_connected'] = True
room3['status'] = 'PLAYING'
room3['current_turn'] = e.WHITE
rooms.ROOMS['9999'] = room3
fake.clear()
asyncio.run(rooms.move('sid_g3', {'x': 2, 'y': 2}))
ok_moves = [ev for ev in fake.emits if ev[0] == 'move_done']
check('guest 轮到时落子成功', len(ok_moves) > 0,
      'move_done=%d' % len(ok_moves))

print('')
print('=== 7. 断线后房间停在 PLAYING 属文档 house rule (gomoku.md 已知问题 #6) ===')
room2 = rooms._new_room('5678', 'sid_h2', '房主')
room2['guest_sid'] = 'sid_g2'
room2['guest_connected'] = True
room2['status'] = 'PLAYING'
rooms.ROOMS['5678'] = room2
asyncio.run(rooms.disconnect('sid_g2'))
check('断线后房间仍为 PLAYING (按文档设计保留, 非本次修复范围)',
      room2['status'] == 'PLAYING',
      'status=%s' % room2['status'])

print('')
print('=== 失败数 = %d ===' % FAILED)
sys.exit(1 if FAILED else 0)
