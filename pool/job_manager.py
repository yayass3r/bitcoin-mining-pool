"""
Job Manager for Bitcoin Mining Pool
====================================
إدارة مهام التعدين وتوزيعها على المعدنين
"""

import asyncio
import time
import hashlib
import struct
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class MiningJob:
    """مهمة تعدين"""
    job_id: str
    height: int
    prev_hash: str
    coinbase1: str
    coinbase2: str
    merkle_branch: List[str]
    version: int
    nbits: str
    ntime: int
    difficulty: float
    clean_jobs: bool = True
    created_at: float = field(default_factory=time.time)
    submissions: int = 0


class JobManager:
    """
    مدير مهام التعدين
    
    المسؤوليات:
    - إنشاء مهام جديدة من Block Templates
    - توزيع المهام على المعدنين
    - تتبع حالة المهام
    """
    
    def __init__(self):
        self.jobs: Dict[str, MiningJob] = {}
        self.current_job: Optional[MiningJob] = None
        self.job_counter: int = 0
        self.max_jobs: int = 100  # الحد الأقصى للمهام المحفوظة
        
    def create_job(self, block_template: Dict) -> MiningJob:
        """
        إنشاء مهمة جديدة من قالب الكتلة
        
        Args:
            block_template: قالب الكتلة من العقدة
            
        Returns:
            مهمة التعدين الجديدة
        """
        self.job_counter += 1
        job_id = f"job_{self.job_counter:08d}"
        
        # استخراج البيانات من القالب
        job = MiningJob(
            job_id=job_id,
            height=block_template.get("height", 0),
            prev_hash=self._reverse_bytes(block_template.get("previousblockhash", "")),
            coinbase1=self._build_coinbase1(block_template),
            coinbase2=self._build_coinbase2(block_template),
            merkle_branch=self._extract_merkle_branches(block_template),
            version=block_template.get("version", 1),
            nbits=block_template.get("bits", ""),
            ntime=block_template.get("curtime", int(time.time())),
            difficulty=block_template.get("difficulty", 0)
        )
        
        # حفظ المهمة
        self.jobs[job_id] = job
        self.current_job = job
        
        # تنظيف المهام القديمة
        self._cleanup_old_jobs()
        
        logger.info(f"📦 مهمة جديدة: {job_id} - الارتفاع: {job.height}")
        
        return job
    
    def get_job(self, job_id: str) -> Optional[MiningJob]:
        """الحصول على مهمة بالمعرف"""
        return self.jobs.get(job_id)
    
    def get_current_job(self) -> Optional[MiningJob]:
        """الحصول على المهمة الحالية"""
        return self.current_job
    
    def format_for_stratum(self, job: MiningJob) -> List:
        """
        تنسيق المهمة لإرسالها عبر Stratum
        
        Returns:
            قائمة المعاملات لـ mining.notify
        """
        return [
            job.job_id,
            job.prev_hash,
            job.coinbase1,
            job.coinbase2,
            job.merkle_branch,
            format(job.version, '08x'),
            job.nbits,
            format(job.ntime, '08x'),
            job.clean_jobs
        ]
    
    def record_submission(self, job_id: str):
        """تسجيل إرسال للمهمة"""
        if job_id in self.jobs:
            self.jobs[job_id].submissions += 1
    
    def _build_coinbase1(self, template: Dict) -> str:
        """
        بناء الجزء الأول من coinbase transaction
        
        Coinbase TX Structure:
        - Version (4 bytes)
        - Input count (varint)
        - Previous output hash (32 bytes, all zeros)
        - Previous output index (4 bytes, 0xFFFFFFFF)
        - Script length (varint)
        - Script (variable - contains height, extranonce space)
        """
        version = struct.pack("<I", template.get("version", 1))
        
        # Input
        prev_hash = bytes(32)  # 32 bytes of zeros
        prev_index = struct.pack("<I", 0xFFFFFFFF)
        
        # Script - نسخة مبسطة
        # في الإنتاج الفعلي: بناء script كامل مع BIP34 height
        height = template.get("height", 0)
        height_script = bytes([0x03]) + struct.pack("<I", height)[:3]
        
        coinbase_script = height_script + b'\x00' * 4  # مساحة extranonce
        
        script_len = bytes([len(coinbase_script)])
        
        coinbase1 = version + bytes([1]) + prev_hash + prev_index + script_len + coinbase_script
        
        return coinbase1.hex()
    
    def _build_coinbase2(self, template: Dict) -> str:
        """
        بناء الجزء الثاني من coinbase transaction
        
        Contains:
        - Sequence (4 bytes)
        - Output count (varint)
        - Output value (8 bytes)
        - Output script (variable)
        - Locktime (4 bytes)
        """
        sequence = struct.pack("<I", 0xFFFFFFFF)
        
        # Output - نسخة مبسطة
        value = struct.pack("<Q", template.get("coinbasevalue", 0))
        
        # Output script - P2PKH placeholder
        output_script = bytes([
            0x76,  # OP_DUP
            0xa9,  # OP_HASH160
            0x14   # Push 20 bytes
        ]) + bytes(20) + bytes([  # Public key hash
            0x88,  # OP_EQUALVERIFY
            0xac   # OP_CHECKSIG
        ])
        
        output_len = bytes([len(output_script)])
        
        locktime = struct.pack("<I", 0)
        
        coinbase2 = sequence + bytes([1]) + value + output_len + output_script + locktime
        
        return coinbase2.hex()
    
    def _extract_merkle_branches(self, template: Dict) -> List[str]:
        """استخراج فروع Merkle من المعاملات"""
        transactions = template.get("transactions", [])
        return [tx.get("hash", "") for tx in transactions]
    
    def _reverse_bytes(self, hex_string: str) -> str:
        """عكس ترتيب البايتات (little-endian to big-endian)"""
        if not hex_string:
            return ""
        return bytes.fromhex(hex_string)[::-1].hex()
    
    def _cleanup_old_jobs(self):
        """تنظيف المهام القديمة"""
        if len(self.jobs) > self.max_jobs:
            # حذف أقدم المهام
            sorted_jobs = sorted(self.jobs.items(), key=lambda x: x[1].created_at)
            for job_id, _ in sorted_jobs[:len(self.jobs) - self.max_jobs]:
                del self.jobs[job_id]
                logger.debug(f"🗑️ تم حذف المهمة القديمة: {job_id}")
    
    def get_stats(self) -> Dict:
        """إحصائيات المدير"""
        total_submissions = sum(job.submissions for job in self.jobs.values())
        
        return {
            "total_jobs": len(self.jobs),
            "current_height": self.current_job.height if self.current_job else 0,
            "current_difficulty": self.current_job.difficulty if self.current_job else 0,
            "total_submissions": total_submissions
        }


# ========================================
# Merkle Tree Builder
# ========================================

class MerkleTree:
    """
    بناء شجرة Merkle للمعاملات
    """
    
    @staticmethod
    def double_sha256(data: bytes) -> bytes:
        """حساب Double SHA256"""
        return hashlib.sha256(hashlib.sha256(data).digest()).digest()
    
    @staticmethod
    def build_root(tx_hashes: List[str]) -> str:
        """
        بناء جذر Merkle من قائمة هاشات المعاملات
        
        Args:
            tx_hashes: قائمة هاشات المعاملات بصيغة hex
            
        Returns:
            جذر Merkle بصيغة hex
        """
        if not tx_hashes:
            return "00" * 32
        
        # تحويل إلى bytes
        hashes = [bytes.fromhex(h)[::-1] for h in tx_hashes]
        
        # بناء الشجرة
        while len(hashes) > 1:
            # إذا كان العدد فردياً، تكرار الأخير
            if len(hashes) % 2:
                hashes.append(hashes[-1])
            
            # دمج كل زوج
            new_hashes = []
            for i in range(0, len(hashes), 2):
                combined = hashes[i] + hashes[i + 1]
                new_hash = MerkleTree.double_sha256(combined)
                new_hashes.append(new_hash)
            
            hashes = new_hashes
        
        # إرجاع النتيجة بصيغة hex (big-endian)
        return hashes[0][::-1].hex()


# ========================================
# مثال الاستخدام
# ========================================

async def main():
    """اختبار مدير المهام"""
    manager = JobManager()
    
    # محاكاة قالب كتلة
    template = {
        "height": 800000,
        "previousblockhash": "0000000000000000000123456789abcdef",
        "version": 4,
        "bits": "17034219",
        "curtime": int(time.time()),
        "difficulty": 50000000000.0,
        "coinbasevalue": 625000000,
        "transactions": [
            {"hash": "abcd" * 16},
            {"hash": "1234" * 16}
        ]
    }
    
    # إنشاء مهمة
    job = manager.create_job(template)
    
    print(f"Job ID: {job.job_id}")
    print(f"Height: {job.height}")
    print(f"Difficulty: {job.difficulty:,.0f}")
    print(f"Stratum Format: {manager.format_for_stratum(job)}")
    
    # إحصائيات
    print(f"Stats: {manager.get_stats()}")


if __name__ == "__main__":
    asyncio.run(main())
