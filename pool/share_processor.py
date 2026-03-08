"""
Share Processor for Bitcoin Mining Pool
========================================
معالجة وتحقق من الشيرات المرسلة من المعدنين
"""

import hashlib
import struct
import time
from typing import Dict, Optional, Tuple
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class Share:
    """شير معدني"""
    worker_name: str
    job_id: str
    extranonce2: str
    ntime: str
    nonce: str
    difficulty: float
    submitted_at: float = field(default_factory=time.time)
    is_valid: bool = False
    is_block: bool = False
    hash_hex: str = ""


class ShareProcessor:
    """
    معالج الشيرات
    
    المسؤوليات:
    - التحقق من صحة الشيرات
    - حساب الهاش والتحقق من الهدف
    - تحديد إذا كان الشير كتلة صحيحة
    """
    
    def __init__(self, target_multiplier: int = 65535):
        """
        Args:
            target_multiplier: معامل تحويل الصعوبة للهدف
        """
        self.target_multiplier = target_multiplier
        self.shares_processed: int = 0
        self.valid_shares: int = 0
        self.blocks_found: int = 0
    
    async def process(
        self,
        worker_name: str,
        job_id: str,
        extranonce2: str,
        ntime: str,
        nonce: str,
        job_data: Dict,
        miner_difficulty: float
    ) -> Share:
        """
        معالجة شير جديد
        
        Args:
            worker_name: اسم العامل
            job_id: معرف المهمة
            extranonce2: extranonce2 من المعدن
            ntime: timestamp من المعدن
            nonce: nonce من المعدن
            job_data: بيانات المهمة
            miner_difficulty: صعوبة المعدن
            
        Returns:
            كائن الشير مع نتائج التحقق
        """
        share = Share(
            worker_name=worker_name,
            job_id=job_id,
            extranonce2=extranonce2,
            ntime=ntime,
            nonce=nonce,
            difficulty=miner_difficulty
        )
        
        self.shares_processed += 1
        
        try:
            # بناء رأس الكتلة
            header = self._build_block_header(
                job_data=job_data,
                extranonce2=extranonce2,
                ntime=ntime,
                nonce=nonce
            )
            
            # حساب الهاش
            block_hash = self._calculate_hash(header)
            share.hash_hex = block_hash.hex()
            
            # التحقق من صحة الشير (يقابل صعوبة المعدن)
            share_target = self._difficulty_to_target(miner_difficulty)
            hash_value = int.from_bytes(block_hash, 'big')
            
            if hash_value <= share_target:
                share.is_valid = True
                self.valid_shares += 1
                
                # التحقق إذا كان كتلة (يقابل صعوبة الشبكة)
                network_target = self._bits_to_target(job_data.get("nbits", ""))
                
                if network_target and hash_value <= network_target:
                    share.is_block = True
                    self.blocks_found += 1
                    logger.success(f"🎉 كتلة جديدة بواسطة {worker_name}!")
                    logger.info(f"   Hash: {share.hash_hex}")
                
                logger.debug(f"✓ شير صحيح من {worker_name}")
            else:
                logger.warning(f"✗ شير غير صحيح من {worker_name}")
                
        except Exception as e:
            logger.error(f"❌ خطأ في معالجة الشير: {e}")
        
        return share
    
    def _build_block_header(
        self,
        job_data: Dict,
        extranonce2: str,
        ntime: str,
        nonce: str
    ) -> bytes:
        """
        بناء رأس الكتلة (80 بايت)
        
        Structure:
        - Version (4 bytes, little-endian)
        - Previous block hash (32 bytes, little-endian)
        - Merkle root (32 bytes, little-endian)
        - Timestamp (4 bytes, little-endian)
        - Bits/difficulty target (4 bytes, little-endian)
        - Nonce (4 bytes, little-endian)
        """
        # Version
        version = struct.pack("<I", job_data.get("version", 1))
        
        # Previous block hash (معكوس)
        prev_hash = bytes.fromhex(job_data.get("prev_hash", ""))[::-1]
        if len(prev_hash) < 32:
            prev_hash = prev_hash + bytes(32 - len(prev_hash))
        
        # Merkle root
        merkle_root = self._calculate_merkle_root(
            coinbase1=job_data.get("coinbase1", ""),
            coinbase2=job_data.get("coinbase2", ""),
            extranonce2=extranonce2,
            merkle_branch=job_data.get("merkle_branch", [])
        )
        
        # Timestamp
        timestamp = struct.pack("<I", int(ntime, 16))
        
        # Bits
        bits = bytes.fromhex(job_data.get("nbits", ""))[::-1]
        if len(bits) < 4:
            bits = bits + bytes(4 - len(bits))
        
        # Nonce
        nonce_bytes = struct.pack("<I", int(nonce, 16))
        
        header = version + prev_hash + merkle_root + timestamp + bits + nonce_bytes
        
        return header
    
    def _calculate_hash(self, header: bytes) -> bytes:
        """
        حساب هاش الكتلة (Double SHA256)
        
        النتيجة معكوسة (big-endian للعرض)
        """
        hash1 = hashlib.sha256(header).digest()
        hash2 = hashlib.sha256(hash1).digest()
        return hash2[::-1]
    
    def _calculate_merkle_root(
        self,
        coinbase1: str,
        coinbase2: str,
        extranonce2: str,
        merkle_branch: list
    ) -> bytes:
        """
        حساب جذر Merkle
        
        Args:
            coinbase1: الجزء الأول من coinbase
            coinbase2: الجزء الثاني من coinbase
            extranonce2: extranonce2 من المعدن
            merkle_branch: فروع Merkle من المعاملات
        """
        # بناء coinbase transaction hash
        coinbase_tx = bytes.fromhex(coinbase1 + extranonce2 + coinbase2)
        coinbase_hash = hashlib.sha256(hashlib.sha256(coinbase_tx).digest()).digest()
        
        # بناء شجرة Merkle
        merkle_root = coinbase_hash
        for branch in merkle_branch:
            branch_hash = bytes.fromhex(branch)[::-1]
            combined = merkle_root + branch_hash
            merkle_root = hashlib.sha256(hashlib.sha256(combined).digest()).digest()
        
        return merkle_root
    
    def _difficulty_to_target(self, difficulty: float) -> int:
        """
        تحويل الصعوبة إلى هدف
        
        كلما زادت الصعوبة، قل الهدف
        """
        # الهدف الأقصى للبيتكوين
        max_target = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
        
        # الهدف = الهدف الأقصى / الصعوبة
        target = int(max_target / difficulty)
        
        return target
    
    def _bits_to_target(self, nbits: str) -> Optional[int]:
        """
        تحويل Bits إلى هدف
        
        Bits format: exponent (1 byte) + coefficient (3 bytes)
        Target = coefficient * 2^(8*(exponent-3))
        """
        if not nbits:
            return None
        
        try:
            bits_bytes = bytes.fromhex(nbits)
            if len(bits_bytes) < 4:
                return None
            
            exponent = bits_bytes[0]
            coefficient = int.from_bytes(bits_bytes[1:4], 'big')
            
            target = coefficient * (2 ** (8 * (exponent - 3)))
            return target
        except Exception:
            return None
    
    def get_stats(self) -> Dict:
        """إحصائيات المعالج"""
        return {
            "shares_processed": self.shares_processed,
            "valid_shares": self.valid_shares,
            "blocks_found": self.blocks_found,
            "efficiency": (self.valid_shares / self.shares_processed * 100) 
                         if self.shares_processed > 0 else 0
        }


# ========================================
# مثال الاستخدام
# ========================================

async def main():
    """اختبار معالج الشيرات"""
    processor = ShareProcessor()
    
    # بيانات المهمة
    job_data = {
        "version": 4,
        "prev_hash": "0000000000000000000123456789abcdef",
        "coinbase1": "01000000",
        "coinbase2": "ffffffff",
        "nbits": "17034219",
        "merkle_branch": []
    }
    
    # معالجة شير
    share = await processor.process(
        worker_name="worker1",
        job_id="job_00000001",
        extranonce2="12345678",
        ntime=format(int(time.time()), '08x'),
        nonce="abcdef12",
        job_data=job_data,
        miner_difficulty=0.001
    )
    
    print(f"Share Valid: {share.is_valid}")
    print(f"Is Block: {share.is_block}")
    print(f"Hash: {share.hash_hex}")
    print(f"Stats: {processor.get_stats()}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
