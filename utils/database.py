"""
Database Manager for Bitcoin Mining Pool
========================================
إدارة قاعدة البيانات لتخزين الشيرات والإحصائيات
"""

import asyncio
import aiosqlite
import json
import time
from typing import Dict, List, Optional
from pathlib import Path
from loguru import logger


class DatabaseManager:
    """
    مدير قاعدة البيانات SQLite
    """
    
    def __init__(self, db_path: str = "./data/mining_pool.db"):
        self.db_path = db_path
        self.db: Optional[aiosqlite.Connection] = None
        
    async def connect(self):
        """الاتصال بقاعدة البيانات"""
        # إنشاء المجلد إذا لم يكن موجوداً
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        self.db = await aiosqlite.connect(self.db_path)
        
        # إنشاء الجداول
        await self._create_tables()
        
        logger.info(f"✅ متصل بقاعدة البيانات: {self.db_path}")
    
    async def disconnect(self):
        """إغلاق الاتصال"""
        if self.db:
            await self.db.close()
            logger.info("🔌 تم إغلاق قاعدة البيانات")
    
    async def _create_tables(self):
        """إنشاء جداول قاعدة البيانات"""
        
        # جدول المعدنين
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS miners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                worker_name TEXT UNIQUE NOT NULL,
                wallet_address TEXT,
                total_shares INTEGER DEFAULT 0,
                valid_shares INTEGER DEFAULT 0,
                invalid_shares INTEGER DEFAULT 0,
                total_hashrate REAL DEFAULT 0,
                first_seen REAL,
                last_seen REAL,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """)
        
        # جدول الشيرات
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS shares (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                miner_id INTEGER,
                job_id TEXT,
                nonce TEXT,
                difficulty REAL,
                is_valid INTEGER DEFAULT 1,
                is_block INTEGER DEFAULT 0,
                submitted_at REAL DEFAULT (strftime('%s', 'now')),
                FOREIGN KEY (miner_id) REFERENCES miners(id)
            )
        """)
        
        # جدول الكتل
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                height INTEGER,
                hash TEXT,
                miner_id INTEGER,
                reward REAL,
                confirmed INTEGER DEFAULT 0,
                found_at REAL DEFAULT (strftime('%s', 'now')),
                FOREIGN KEY (miner_id) REFERENCES miners(id)
            )
        """)
        
        # جدول المدفوعات
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS payouts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                miner_id INTEGER,
                amount REAL,
                tx_hash TEXT,
                status TEXT DEFAULT 'pending',
                created_at REAL DEFAULT (strftime('%s', 'now')),
                processed_at REAL,
                FOREIGN KEY (miner_id) REFERENCES miners(id)
            )
        """)
        
        await self.db.commit()
        logger.info("📊 تم إنشاء جداول قاعدة البيانات")
    
    # ========================================
    # عمليات المعدنين
    # ========================================
    
    async def register_miner(self, worker_name: str, wallet_address: str = "") -> int:
        """تسجيل معدن جديد"""
        now = time.time()
        
        cursor = await self.db.execute(
            """
            INSERT INTO miners (worker_name, wallet_address, first_seen, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(worker_name) DO UPDATE SET last_seen = ?
            RETURNING id
            """,
            (worker_name, wallet_address, now, now, now)
        )
        
        row = await cursor.fetchone()
        await self.db.commit()
        
        return row[0] if row else 0
    
    async def get_miner(self, worker_name: str) -> Optional[Dict]:
        """الحصول على بيانات المعدن"""
        cursor = await self.db.execute(
            "SELECT * FROM miners WHERE worker_name = ?",
            (worker_name,)
        )
        row = await cursor.fetchone()
        
        if row:
            return {
                "id": row[0],
                "worker_name": row[1],
                "wallet_address": row[2],
                "total_shares": row[3],
                "valid_shares": row[4],
                "invalid_shares": row[5],
                "total_hashrate": row[6],
                "first_seen": row[7],
                "last_seen": row[8]
            }
        return None
    
    async def update_miner_stats(
        self,
        worker_name: str,
        shares: int = 0,
        valid: int = 0,
        invalid: int = 0,
        hashrate: float = 0
    ):
        """تحديث إحصائيات المعدن"""
        await self.db.execute(
            """
            UPDATE miners SET
                total_shares = total_shares + ?,
                valid_shares = valid_shares + ?,
                invalid_shares = invalid_shares + ?,
                total_hashrate = ?,
                last_seen = ?
            WHERE worker_name = ?
            """,
            (shares, valid, invalid, hashrate, time.time(), worker_name)
        )
        await self.db.commit()
    
    # ========================================
    # عمليات الشيرات
    # ========================================
    
    async def record_share(
        self,
        miner_id: int,
        job_id: str,
        nonce: str,
        difficulty: float,
        is_valid: bool = True,
        is_block: bool = False
    ):
        """تسجيل شير جديد"""
        await self.db.execute(
            """
            INSERT INTO shares (miner_id, job_id, nonce, difficulty, is_valid, is_block)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (miner_id, job_id, nonce, difficulty, 1 if is_valid else 0, 1 if is_block else 0)
        )
        await self.db.commit()
    
    async def get_miner_shares(self, miner_id: int, limit: int = 100) -> List[Dict]:
        """الحصول على شيرات المعدن"""
        cursor = await self.db.execute(
            """
            SELECT * FROM shares WHERE miner_id = ?
            ORDER BY submitted_at DESC LIMIT ?
            """,
            (miner_id, limit)
        )
        rows = await cursor.fetchall()
        
        return [
            {
                "id": row[0],
                "miner_id": row[1],
                "job_id": row[2],
                "nonce": row[3],
                "difficulty": row[4],
                "is_valid": bool(row[5]),
                "is_block": bool(row[6]),
                "submitted_at": row[7]
            }
            for row in rows
        ]
    
    # ========================================
    # عمليات الكتل
    # ========================================
    
    async def record_block(
        self,
        height: int,
        block_hash: str,
        miner_id: int,
        reward: float = 0
    ):
        """تسجيل كتلة جديدة"""
        await self.db.execute(
            """
            INSERT INTO blocks (height, hash, miner_id, reward)
            VALUES (?, ?, ?, ?)
            """,
            (height, block_hash, miner_id, reward)
        )
        await self.db.commit()
        logger.success(f"🎉 تم تسجيل الكتلة #{height}")
    
    async def get_blocks(self, limit: int = 50) -> List[Dict]:
        """الحصول على قائمة الكتل"""
        cursor = await self.db.execute(
            """
            SELECT b.*, m.worker_name FROM blocks b
            JOIN miners m ON b.miner_id = m.id
            ORDER BY b.found_at DESC LIMIT ?
            """,
            (limit,)
        )
        rows = await cursor.fetchall()
        
        return [
            {
                "id": row[0],
                "height": row[1],
                "hash": row[2],
                "miner_id": row[3],
                "reward": row[4],
                "confirmed": bool(row[5]),
                "found_at": row[6],
                "worker_name": row[7]
            }
            for row in rows
        ]
    
    # ========================================
    # الإحصائيات
    # ========================================
    
    async def get_pool_stats(self) -> Dict:
        """الحصول على إحصائيات الحوض"""
        # إجمالي المعدنين
        cursor = await self.db.execute("SELECT COUNT(*) FROM miners")
        total_miners = (await cursor.fetchone())[0]
        
        # إجمالي الشيرات
        cursor = await self.db.execute("SELECT COUNT(*) FROM shares")
        total_shares = (await cursor.fetchone())[0]
        
        # إجمالي الكتل
        cursor = await self.db.execute("SELECT COUNT(*) FROM blocks")
        total_blocks = (await cursor.fetchone())[0]
        
        # المعدنين النشطين (آخر ساعة)
        cursor = await self.db.execute(
            "SELECT COUNT(*) FROM miners WHERE last_seen > ?",
            (time.time() - 3600,)
        )
        active_miners = (await cursor.fetchone())[0]
        
        return {
            "total_miners": total_miners,
            "active_miners": active_miners,
            "total_shares": total_shares,
            "total_blocks": total_blocks
        }
    
    async def get_leaderboard(self, limit: int = 10) -> List[Dict]:
        """الحصول على لوحة المتصدرين"""
        cursor = await self.db.execute(
            """
            SELECT worker_name, valid_shares, total_hashrate
            FROM miners
            ORDER BY valid_shares DESC LIMIT ?
            """,
            (limit,)
        )
        rows = await cursor.fetchall()
        
        return [
            {
                "rank": i + 1,
                "worker_name": row[0],
                "valid_shares": row[1],
                "hashrate": row[2]
            }
            for i, row in enumerate(rows)
        ]


# ========================================
# مثال الاستخدام
# ========================================
async def main():
    db = DatabaseManager("./data/mining_pool.db")
    await db.connect()
    
    # تسجيل معدن
    miner_id = await db.register_miner("worker1", "bc1q...")
    print(f"Miner ID: {miner_id}")
    
    # تسجيل شير
    await db.record_share(miner_id, "job_1", "abc123", 0.001)
    
    # الإحصائيات
    stats = await db.get_pool_stats()
    print(f"Pool Stats: {stats}")
    
    await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
