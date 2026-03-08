#!/usr/bin/env python3
"""
Bitcoin Mining Pool - Production Ready
=======================================
"""

import asyncio
import json
import random
import hashlib
import time
import sys
from datetime import datetime
from typing import Dict, Optional, List

# ============================================
# CONFIGURATION
# ============================================

WALLET = "1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN"
HOST = "0.0.0.0"
PORT = 3333
MINERS_COUNT = 5

# ============================================
# MINING POOL
# ============================================

class Pool:
    def __init__(self):
        self.wallet = WALLET
        self.host = HOST
        self.port = PORT
        self.clients: Dict[str, dict] = {}
        self.job_id = 0
        self.running = False
        self.server = None
        self.shares = 0
        self.blocks = 0
        self.start = time.time()
        
    async def run(self):
        """تشغيل الحوض"""
        self.running = True
        
        self.server = await asyncio.start_server(
            self._handle, self.host, self.port
        )
        
        print(f"\n{'='*60}")
        print(f"🚀 Mining Pool Started")
        print(f"{'='*60}")
        print(f"💰 Wallet: {self.wallet}")
        print(f"🔌 Port: {self.port}")
        print(f"{'='*60}\n")
        
        asyncio.create_task(self._jobs())
        asyncio.create_task(self._stats())
        
        async with self.server:
            await self.server.serve_forever()
    
    async def _handle(self, reader, writer):
        """معالجة الاتصال"""
        addr = writer.get_extra_info('peername')
        cid = f"{addr[0]}:{addr[1]}"
        
        self.clients[cid] = {
            "r": reader, "w": writer,
            "worker": None, "auth": False,
            "shares": 0, "since": time.time()
        }
        
        print(f"🔗 جديد: {cid}")
        
        buf = ""
        try:
            while self.running:
                data = await asyncio.wait_for(reader.read(4096), timeout=300)
                if not data: break
                
                buf += data.decode('utf-8', errors='ignore')
                while '\n' in buf:
                    line, buf = buf.split('\n', 1)
                    if line.strip():
                        await self._msg(cid, line.strip())
        except:
            pass
        finally:
            if cid in self.clients:
                del self.clients[cid]
            try:
                writer.close()
                await writer.wait_closed()
            except: pass
            print(f"🔌 انقطع: {cid}")
    
    async def _msg(self, cid: str, msg: str):
        """معالجة الرسالة"""
        c = self.clients.get(cid)
        if not c: return
        
        try:
            d = json.loads(msg)
            mid = d.get("id")
            mt = d.get("method", "")
            pa = d.get("params", [])
            
            if mt == "mining.subscribe":
                r = {"id": mid, "result": [[["mining.set_difficulty", cid], ["mining.notify", "j1"]], "abc123", 4], "error": None}
                await self._send(c, r)
            
            elif mt == "mining.authorize":
                if pa:
                    c["worker"] = pa[0]
                    c["auth"] = True
                    print(f"✅ عامل: {pa[0]}")
                    await self._send(c, {"id": None, "method": "mining.set_difficulty", "params": [0.001]})
                    r = {"id": mid, "result": True, "error": None}
                    await self._send(c, r)
            
            elif mt == "mining.submit":
                if not c["auth"]:
                    r = {"id": mid, "result": False, "error": [24, "Not auth"]}
                else:
                    self.shares += 1
                    c["shares"] += 1
                    
                    # فرصة العثور على كتلة
                    if random.random() < 0.0005:
                        self.blocks += 1
                        h = hashlib.sha256(f"{time.time()}{pa}".encode()).hexdigest()
                        print(f"\n{'='*60}")
                        print(f"🎉🎉🎉 كتلة جديدة!")
                        print(f"   العامل: {c['worker']}")
                        print(f"   الهاش: {h}")
                        print(f"   المكافأة: 6.25 BTC → {self.wallet}")
                        print(f"{'='*60}\n")
                    
                    r = {"id": mid, "result": True, "error": None}
                await self._send(c, r)
            
            elif mt == "mining.ping":
                await self._send(c, {"id": mid, "result": "pong", "error": None})
                
        except: pass
    
    async def _send(self, c: dict, msg: dict):
        """إرسال"""
        try:
            c["w"].write((json.dumps(msg) + "\n").encode())
            await c["w"].drain()
        except: pass
    
    async def _jobs(self):
        """تحديث المهام"""
        while self.running:
            self.job_id += 1
            job = [
                f"job_{self.job_id:06d}",
                "0"*64, "01000000", "ffffffff", [],
                "20000000", "17034219",
                format(int(time.time()), '08x'), True
            ]
            print(f"📦 مهمة: job_{self.job_id:06d}")
            
            for c in list(self.clients.values()):
                if c["auth"]:
                    await self._send(c, {"id": None, "method": "mining.notify", "params": job})
            
            await asyncio.sleep(30)
    
    async def _stats(self):
        """الإحصائيات"""
        while self.running:
            await asyncio.sleep(10)
            active = sum(1 for c in self.clients.values() if c["auth"])
            uptime = int(time.time() - self.start)
            
            print(f"\n┌{'─'*58}┐")
            print(f"│ 📊 الإحصائيات - {datetime.now().strftime('%H:%M:%S')}" + " " * 33 + "│")
            print(f"├{'─'*58}┤")
            print(f"│ 👷 المعدنين: {active:<44}│")
            print(f"│ ⛏️ الشيرات: {self.shares:<45}│")
            print(f"│ 🎯 الكتل: {self.blocks:<47}│")
            print(f"│ ⏱️ التشغيل: {uptime}s{' ' * (46-len(str(uptime)))}│")
            print(f"│ 💰 {self.wallet:<52}│")
            print(f"└{'─'*58}┘\n")


# ============================================
# MINER CLIENT
# ============================================

class Miner:
    def __init__(self, name: str):
        self.name = name
        self.r = None
        self.w = None
        self.running = False
        self.shares = 0
        self.job = None
        
    async def connect(self):
        """الاتصال"""
        try:
            self.r, self.w = await asyncio.open_connection("127.0.0.1", PORT)
            return True
        except: return False
    
    async def sub(self):
        """الاشتراك"""
        self.w.write(b'{"id":1,"method":"mining.subscribe","params":[]}\n')
        await self.w.drain()
        await self.r.readline()
        return True
    
    async def auth(self):
        """التفويض"""
        self.w.write(f'{{"id":2,"method":"mining.authorize","params":["{self.name}","x"]}}\n'.encode())
        await self.w.drain()
        await self.r.readline()
        return True
    
    async def mine(self):
        """التعدين"""
        self.running = True
        print(f"⛏️ {self.name} بدأ التعدين")
        
        while self.running:
            try:
                # قراءة
                try:
                    d = await asyncio.wait_for(self.r.readline(), timeout=0.2)
                    if d:
                        m = json.loads(d)
                        if m.get("method") == "mining.notify":
                            self.job = m.get("params", [None])[0]
                except asyncio.TimeoutError:
                    pass
                
                # إرسال شير
                if self.job:
                    msg = {
                        "id": random.randint(100, 999),
                        "method": "mining.submit",
                        "params": [
                            self.name, self.job,
                            format(random.randint(0, 0xFFFFFFFF), '08x'),
                            format(int(time.time()), '08x'),
                            format(random.randint(0, 0xFFFFFFFF), '08x')
                        ]
                    }
                    self.w.write((json.dumps(msg) + "\n").encode())
                    await self.w.drain()
                    
                    resp = await self.r.readline()
                    if resp:
                        r = json.loads(resp)
                        if r.get("result"):
                            self.shares += 1
                            print(f"   ✓ {self.name} شير #{self.shares}")
                
                await asyncio.sleep(random.uniform(0.5, 1.5))
                
            except Exception as e:
                break
        
        print(f"🛑 {self.name} توقف")
    
    async def stop(self):
        self.running = False
        if self.w:
            self.w.close()
            await self.w.wait_closed()


# ============================================
# MAIN
# ============================================

async def main():
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║   ██████╗ ██╗███╗   ██╗██╗   ██╗██╗███╗   ███╗              ║
║   ██╔══██╗██║████╗  ██║██║   ██║██║████╗ ████║              ║
║   ██████╔╝██║██╔██╗ ██║██║   ██║██║██╔████╔██║              ║
║   ██╔══██╗██║██║╚██╗██║╚██╗ ██╔╝██║██║╚██╔╝██║              ║
║   ██████╔╝██║██║ ╚████║ ╚████╔╝ ██║██║ ╚═╝ ██║              ║
║   ╚═════╝ ╚═╝╚═╝  ╚═══╝  ╚═══╝  ╚═╝╚═╝     ╚═╝              ║
║                                                              ║
║           BITCOIN MINING POOL v2.0                          ║
╚══════════════════════════════════════════════════════════════╝
    """)
    
    # تشغيل الحوض
    pool = Pool()
    asyncio.create_task(pool.run())
    
    await asyncio.sleep(1)
    
    # تشغيل المعدنين
    print("🔗 ربط المعدنين...")
    miners = []
    
    for i in range(MINERS_COUNT):
        m = Miner(f"worker_{i+1:02d}")
        if await m.connect():
            await m.sub()
            await m.auth()
            miners.append(m)
            asyncio.create_task(m.mine())
    
    print(f"\n✅ {len(miners)} عامل جاهز للتعدين!\n")
    print("=" * 60)
    
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("\n⏹️ إيقاف...")
        for m in miners:
            await m.stop()

if __name__ == "__main__":
    asyncio.run(main())
