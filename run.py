#!/usr/bin/env python3
"""
Bitcoin Mining Pool - Complete Startup Script
==============================================
سكربت تشغيل شامل لحوض تعدين البيتكوين
"""

import asyncio
import json
import random
import hashlib
import time
import sys
import os
from pathlib import Path
from datetime import datetime

# إضافة المسار
sys.path.insert(0, str(Path(__file__).parent))

# ============================================
# مكونات حوض التعدين
# ============================================

class StratumPool:
    """حوض تعدين Stratum مبسط وجاهز للعمل"""
    
    def __init__(self, host="0.0.0.0", port=3333, wallet="1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN"):
        self.host = host
        self.port = port
        self.wallet = wallet
        self.connections = {}
        self.current_job = None
        self.job_counter = 0
        self.running = False
        self.server = None
        self.total_shares = 0
        self.blocks_found = 0
        
    async def start(self):
        """تشغيل الخادم"""
        print(f"\n{'='*60}")
        print(f"🚀 بدء تشغيل حوض التعدين")
        print(f"{'='*60}")
        print(f"💰 المحفظة: {self.wallet}")
        print(f"🔌 المنفذ: {self.port}")
        print(f"{'='*60}\n")
        
        self.running = True
        
        # بدء خادم Stratum
        self.server = await asyncio.start_server(
            self.handle_client,
            self.host,
            self.port
        )
        
        addr = self.server.sockets[0].getsockname()
        print(f"✅ خادم Stratum يعمل على {addr[0]}:{addr[1]}")
        print(f"⏳ في انتظار اتصالات المعدنين...\n")
        
        # بدء مهمة تحديث الكتل
        asyncio.create_task(self.block_updater())
        
        # بدء طباعة الإحصائيات
        asyncio.create_task(self.stats_printer())
        
        async with self.server:
            await self.server.serve_forever()
    
    async def handle_client(self, reader, writer):
        """معالجة اتصال العميل"""
        addr = writer.get_extra_info('peername')
        client_id = f"{addr[0]}:{addr[1]}"
        
        print(f"🔗 اتصال جديد: {client_id}")
        
        self.connections[client_id] = {
            "reader": reader,
            "writer": writer,
            "worker": None,
            "authorized": False,
            "shares": 0,
            "connected_at": time.time()
        }
        
        buffer = ""
        
        try:
            while self.running:
                data = await asyncio.wait_for(reader.read(4096), timeout=300)
                if not data:
                    break
                
                buffer += data.decode('utf-8', errors='ignore')
                
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    if line.strip():
                        response = await self.process_message(client_id, line.strip())
                        if response:
                            writer.write((json.dumps(response) + "\n").encode())
                            await writer.drain()
                            
        except asyncio.TimeoutError:
            print(f"⏱️ انتهت مهلة: {client_id}")
        except Exception as e:
            print(f"❌ خطأ: {client_id} - {e}")
        finally:
            if client_id in self.connections:
                del self.connections[client_id]
            writer.close()
            await writer.wait_closed()
            print(f"🔌 انقطع: {client_id}")
    
    async def process_message(self, client_id, message):
        """معالجة رسالة Stratum"""
        try:
            data = json.loads(message)
            msg_id = data.get("id")
            method = data.get("method", "")
            params = data.get("params", [])
            
            client = self.connections.get(client_id)
            
            if method == "mining.subscribe":
                return await self.handle_subscribe(client_id, msg_id, params)
            
            elif method == "mining.authorize":
                return await self.handle_authorize(client, msg_id, params)
            
            elif method == "mining.submit":
                return await self.handle_submit(client, msg_id, params)
            
            elif method == "mining.configure":
                return {"id": msg_id, "result": {"minimum-difficulty": True}, "error": None}
            
            elif method == "mining.ping":
                return {"id": msg_id, "result": "pong", "error": None}
            
            else:
                return {"id": msg_id, "result": None, "error": [20, "Method not found"]}
                
        except json.JSONDecodeError:
            return None
    
    async def handle_subscribe(self, client_id, msg_id, params):
        """معالجة الاشتراك"""
        extranonce1 = hashlib.sha256(client_id.encode()).hexdigest()[:8]
        
        return {
            "id": msg_id,
            "result": [
                [
                    ["mining.set_difficulty", client_id],
                    ["mining.notify", "job_00000001"]
                ],
                extranonce1,
                4
            ],
            "error": None
        }
    
    async def handle_authorize(self, client, msg_id, params):
        """معالجة التفويض"""
        if len(params) >= 1:
            client["worker"] = params[0]
            client["authorized"] = True
            
            print(f"✅ عامل مفوض: {params[0]}")
            
            # إرسال صعوبة
            await self.send_notification(client, "mining.set_difficulty", [0.001])
            
            # إرسال مهمة
            if self.current_job:
                await self.send_notification(client, "mining.notify", self.current_job)
            
            return {"id": msg_id, "result": True, "error": None}
        
        return {"id": msg_id, "result": False, "error": [24, "Unauthorized"]}
    
    async def handle_submit(self, client, msg_id, params):
        """معالجة الشير"""
        if not client["authorized"]:
            return {"id": msg_id, "result": False, "error": [24, "Not authorized"]}
        
        if len(params) < 5:
            return {"id": msg_id, "result": False, "error": [22, "Invalid params"]}
        
        worker, job_id, extranonce2, ntime, nonce = params[:5]
        
        # محاكاة التحقق (قبول جميع الشيرات)
        self.total_shares += 1
        client["shares"] += 1
        
        # فرصة عشوائية للعثور على كتلة (للمحاكاة)
        is_block = random.random() < 0.0001  # 0.01% فرصة
        
        if is_block:
            self.blocks_found += 1
            block_hash = hashlib.sha256(f"{job_id}{nonce}".encode()).hexdigest()
            print(f"\n{'='*60}")
            print(f"🎉🎉🎉 كتلة جديدة!")
            print(f"   العامل: {worker}")
            print(f"   الهاش: {block_hash}")
            print(f"   المكافأة: 6.25 BTC")
            print(f"{'='*60}\n")
        
        return {"id": msg_id, "result": True, "error": None}
    
    async def send_notification(self, client, method, params):
        """إرسال إشعار للعميل"""
        msg = {"id": None, "method": method, "params": params}
        client["writer"].write((json.dumps(msg) + "\n").encode())
        await client["writer"].drain()
    
    async def block_updater(self):
        """تحديث الكتل"""
        while self.running:
            self.job_counter += 1
            
            # إنشاء مهمة جديدة
            self.current_job = [
                f"job_{self.job_counter:08d}",
                "0" * 64,  # prev_hash
                "01000000",  # coinbase1
                "ffffffff",  # coinbase2
                [],  # merkle_branch
                "20000000",  # version
                "17034219",  # nbits
                format(int(time.time()), '08x'),  # ntime
                True  # clean_jobs
            ]
            
            print(f"📦 مهمة جديدة: job_{self.job_counter:08d}")
            
            # إرسال للعملاء
            for client in self.connections.values():
                if client["authorized"]:
                    try:
                        await self.send_notification(client, "mining.notify", self.current_job)
                    except:
                        pass
            
            await asyncio.sleep(30)
    
    async def stats_printer(self):
        """طباعة الإحصائيات"""
        while self.running:
            await asyncio.sleep(10)
            
            active_miners = sum(1 for c in self.connections.values() if c["authorized"])
            
            print(f"\n📊 الإحصائيات: {datetime.now().strftime('%H:%M:%S')}")
            print(f"   المعدنين النشطين: {active_miners}")
            print(f"   إجمالي الشيرات: {self.total_shares}")
            print(f"   الكتل المكتشفة: {self.blocks_found}")
            print(f"   المحفظة: {self.wallet}")
    
    async def stop(self):
        """إيقاف الخادم"""
        self.running = False
        if self.server:
            self.server.close()
        print("\n🛑 تم إيقاف حوض التعدين")


# ============================================
# محاكي التعدين
# ============================================

class MiningClient:
    """عميل تعدين محاكي"""
    
    def __init__(self, pool_host="127.0.0.1", pool_port=3333, worker="worker_01"):
        self.pool_host = pool_host
        self.pool_port = pool_port
        self.worker = worker
        self.reader = None
        self.writer = None
        self.shares = 0
        self.running = False
        
    async def connect(self):
        """الاتصال بالحوض"""
        try:
            self.reader, self.writer = await asyncio.open_connection(
                self.pool_host, self.pool_port
            )
            print(f"✅ متصل بالحوض: {self.pool_host}:{self.pool_port}")
            return True
        except Exception as e:
            print(f"❌ فشل الاتصال: {e}")
            return False
    
    async def subscribe(self):
        """الاشتراك"""
        msg = {"id": 1, "method": "mining.subscribe", "params": []}
        self.writer.write((json.dumps(msg) + "\n").encode())
        await self.writer.drain()
        
        response = await self.reader.readline()
        return response is not None
    
    async def authorize(self):
        """التفويض"""
        msg = {"id": 2, "method": "mining.authorize", "params": [self.worker, "x"]}
        self.writer.write((json.dumps(msg) + "\n").encode())
        await self.writer.drain()
        
        response = await self.reader.readline()
        return response is not None
    
    async def mine(self):
        """التعدين"""
        self.running = True
        job_id = None
        
        print(f"⛏️ التعدين بدأ: {self.worker}")
        
        while self.running:
            try:
                # قراءة الإشعارات
                try:
                    data = await asyncio.wait_for(self.reader.readline(), timeout=0.5)
                    if data:
                        msg = json.loads(data.decode())
                        if msg.get("method") == "mining.notify":
                            job_id = msg.get("params", [None])[0]
                except asyncio.TimeoutError:
                    pass
                
                # إرسال شير
                if job_id:
                    msg = {
                        "id": random.randint(1000, 9999),
                        "method": "mining.submit",
                        "params": [
                            self.worker,
                            job_id,
                            format(random.randint(0, 0xFFFFFFFF), '08x'),
                            format(int(time.time()), '08x'),
                            format(random.randint(0, 0xFFFFFFFF), '08x')
                        ]
                    }
                    self.writer.write((json.dumps(msg) + "\n").encode())
                    await self.writer.drain()
                    
                    response = await self.reader.readline()
                    if response:
                        resp = json.loads(response.decode())
                        if resp.get("result"):
                            self.shares += 1
                            print(f"✓ شير من {self.worker} (#{self.shares})")
                
                await asyncio.sleep(random.uniform(1, 3))
                
            except Exception as e:
                print(f"❌ خطأ: {e}")
                break
    
    async def stop(self):
        """إيقاف"""
        self.running = False
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()


# ============================================
# التشغيل الرئيسي
# ============================================

async def run_pool_and_miners():
    """تشغيل الحوض والمعدنين معاً"""
    
    # إنشاء الحوض
    pool = StratumPool(
        host="0.0.0.0",
        port=3333,
        wallet="1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN"
    )
    
    # تشغيل الحوض في الخلفية
    pool_task = asyncio.create_task(pool.start())
    
    # انتظار بدء الخادم
    await asyncio.sleep(1)
    
    # إنشاء معدنين
    miners = []
    for i in range(3):  # 3 معدنين
        miner = MiningClient(worker=f"worker_{i+1:02d}")
        miners.append(miner)
    
    # اتصال المعدنين
    print("\n🔗 ربط المعدنين بالحوض...")
    for miner in miners:
        if await miner.connect():
            await miner.subscribe()
            await miner.authorize()
            asyncio.create_task(miner.mine())
    
    print("\n" + "=" * 60)
    print("⛏️ التعدين نشط!")
    print("=" * 60)
    
    # انتظار
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("\n⏹️ إيقاف...")
        for miner in miners:
            await miner.stop()
        await pool.stop()


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║   ██████╗ ██╗███╗   ██╗██╗   ██╗██╗███╗   ███╗              ║
║   ██╔══██╗██║████╗  ██║██║   ██║██║████╗ ████║              ║
║   ██████╔╝██║██╔██╗ ██║██║   ██║██║██╔████╔██║              ║
║   ██╔══██╗██║██║╚██╗██║╚██╗ ██╔╝██║██║╚██╔╝██║              ║
║   ██████╔╝██║██║ ╚████║ ╚████╔╝ ██║██║ ╚═╝ ██║              ║
║   ╚═════╝ ╚═╝╚═╝  ╚═══╝  ╚═══╝  ╚═╝╚═╝     ╚═╝              ║
║                                                              ║
║              MINING POOL & SIMULATOR                         ║
║                    Ready to Mine!                            ║
║                                                              ║
║   💰 Wallet: 1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN             ║
║   🔌 Port: 3333                                              ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """)
    
    asyncio.run(run_pool_and_miners())
