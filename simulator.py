#!/usr/bin/env python3
"""
Bitcoin Mining Simulator
========================
محاكي تعدين بيتكوين للاختبار والتوضيح
"""

import asyncio
import json
import random
import hashlib
import struct
import time
import os
import sys
from pathlib import Path

# إضافة مسار المشروع
sys.path.insert(0, str(Path(__file__).parent))


class MiningSimulator:
    """
    محاكي تعدين بيتكوين كامل
    يحاكي عمل أجهزة التعدين الحقيقية
    """
    
    def __init__(self, pool_host: str = "127.0.0.1", pool_port: int = 3333):
        self.pool_host = pool_host
        self.pool_port = pool_port
        self.reader: asyncio.StreamReader = None
        self.writer: asyncio.StreamWriter = None
        self.worker_name = "sim_worker_01"
        self.extranonce1 = ""
        self.extranonce2_size = 4
        self.job_id = ""
        self.difficulty = 1.0
        self.shares_found = 0
        self.running = False
        
        # Wallet for rewards
        self.wallet_address = "1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN"
        
    async def connect(self):
        """الاتصال بحوض التعدين"""
        print(f"🔗 جاري الاتصال بـ {self.pool_host}:{self.pool_port}...")
        
        try:
            self.reader, self.writer = await asyncio.open_connection(
                self.pool_host, self.pool_port
            )
            print(f"✅ متصل بالحوض!")
            return True
        except Exception as e:
            print(f"❌ فشل الاتصال: {e}")
            return False
    
    async def send_message(self, msg: dict):
        """إرسال رسالة للحوض"""
        data = json.dumps(msg) + "\n"
        self.writer.write(data.encode())
        await self.writer.drain()
    
    async def receive_message(self) -> dict:
        """استقبال رسالة من الحوض"""
        data = await self.reader.readline()
        if data:
            return json.loads(data.decode().strip())
        return None
    
    async def subscribe(self):
        """الاشتراك في الحوض"""
        print("📡 إرسال طلب الاشتراك...")
        
        await self.send_message({
            "id": 1,
            "method": "mining.subscribe",
            "params": [f"mining-simulator/1.0.0"]
        })
        
        response = await self.receive_message()
        if response and "result" in response:
            self.extranonce1 = response["result"][1]
            self.extranonce2_size = response["result"][2]
            print(f"✅ تم الاشتراك!")
            print(f"   Extranonce1: {self.extranonce1}")
            print(f"   Extranonce2 Size: {self.extranonce2_size}")
            return True
        return False
    
    async def authorize(self):
        """تفويض العامل"""
        print(f"👤 تفويض العامل: {self.worker_name}...")
        
        await self.send_message({
            "id": 2,
            "method": "mining.authorize",
            "params": [self.worker_name, "x"]
        })
        
        response = await self.receive_message()
        if response and response.get("result"):
            print(f"✅ تم تفويض العامل!")
            return True
        return False
    
    async def configure(self):
        """تكوين المعدن"""
        print("⚙️ تكوين المعدن...")
        
        await self.send_message({
            "id": 3,
            "method": "mining.configure",
            "params": [{"minimum-difficulty": 0.001}]
        })
        
        response = await self.receive_message()
        if response:
            print(f"✅ تم التكوين!")
            return True
        return False
    
    def generate_nonce(self) -> str:
        """توليد nonce عشوائي"""
        return format(random.randint(0, 0xFFFFFFFF), '08x')
    
    def generate_extranonce2(self) -> str:
        """توليد extranonce2"""
        return format(random.randint(0, 0xFFFFFFFF), '08x')
    
    async def submit_share(self, job_id: str, extranonce2: str, ntime: str, nonce: str):
        """إرسال شير للحوض"""
        await self.send_message({
            "id": random.randint(1000, 9999),
            "method": "mining.submit",
            "params": [self.worker_name, job_id, extranonce2, ntime, nonce]
        })
        
        response = await self.receive_message()
        if response:
            if response.get("result"):
                self.shares_found += 1
                print(f"✅ شير مقبول! (المجموع: {self.shares_found})")
                return True
            else:
                print(f"❌ شير مرفوض: {response.get('error')}")
        return False
    
    async def mine_loop(self):
        """حلقة التعدين الرئيسية"""
        print("\n" + "=" * 60)
        print("⛏️ بدء التعدين...")
        print(f"💰 المحفظة: {self.wallet_address}")
        print("=" * 60 + "\n")
        
        self.running = True
        last_job_time = time.time()
        current_job = None
        
        while self.running:
            try:
                # قراءة الرسائل الواردة
                try:
                    data = await asyncio.wait_for(
                        self.reader.readline(),
                        timeout=0.1
                    )
                    
                    if data:
                        msg = json.loads(data.decode().strip())
                        await self.handle_notification(msg)
                        
                        if msg.get("method") == "mining.notify":
                            current_job = msg.get("params", [])
                            last_job_time = time.time()
                            
                except asyncio.TimeoutError:
                    pass
                
                # محاكاة التعدين
                if current_job and time.time() - last_job_time < 60:
                    # محاكاة العثور على شير كل 2-5 ثواني
                    await asyncio.sleep(random.uniform(2, 5))
                    
                    job_id = current_job[0]
                    extranonce2 = self.generate_extranonce2()
                    ntime = current_job[7] if len(current_job) > 7 else format(int(time.time()), '08x')
                    nonce = self.generate_nonce()
                    
                    # إرسال الشير
                    print(f"🔨 التعدين... Job: {job_id}")
                    await self.submit_share(job_id, extranonce2, ntime, nonce)
                else:
                    await asyncio.sleep(0.5)
                    
            except Exception as e:
                print(f"❌ خطأ في التعدين: {e}")
                break
    
    async def handle_notification(self, msg: dict):
        """معالجة الإشعارات من الحوض"""
        method = msg.get("method", "")
        
        if method == "mining.notify":
            params = msg.get("params", [])
            job_id = params[0] if params else "unknown"
            clean = params[8] if len(params) > 8 else True
            
            print(f"\n📦 مهمة جديدة: {job_id}")
            if clean:
                print("   (Clean jobs - إعادة تعيين)")
                
        elif method == "mining.set_difficulty":
            params = msg.get("params", [])
            self.difficulty = params[0] if params else 1.0
            print(f"\n📊 ضبط الصعوبة: {self.difficulty}")
    
    async def run(self):
        """تشغيل المحاكي"""
        print("\n" + "=" * 60)
        print("🚀 Bitcoin Mining Simulator v1.0")
        print("=" * 60)
        
        if not await self.connect():
            return False
        
        if not await self.subscribe():
            return False
        
        if not await self.authorize():
            return False
        
        # بدء التعدين
        await self.mine_loop()
        
        return True
    
    async def stop(self):
        """إيقاف المحاكي"""
        self.running = False
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
        print("\n🛑 تم إيقاف المحاكي")


async def main():
    """تشغيل المحاكي"""
    simulator = MiningSimulator(
        pool_host="127.0.0.1",
        pool_port=3333
    )
    
    try:
        await simulator.run()
    except KeyboardInterrupt:
        print("\n⌨️ تم المقاطعة...")
    finally:
        await simulator.stop()


if __name__ == "__main__":
    asyncio.run(main())
