"""
Bitcoin RPC Client
==================
الاتصال بعقدة البيتكوين عبر RPC لجلب Block Templates
"""

import asyncio
import aiohttp
import json
import hashlib
import struct
import time
from typing import Dict, Any, Optional
from loguru import logger


class BitcoinRPCClient:
    """
    عميل RPC للاتصال بعقدة البيتكوين
    """
    
    def __init__(self, host: str, port: int, user: str, password: str):
        """
        تهيئة عميل RPC
        
        Args:
            host: عنوان عقدة البيتكوين
            port: منفذ RPC
            user: اسم المستخدم RPC
            password: كلمة مرور RPC
        """
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.url = f"http://{host}:{port}/"
        self.auth = aiohttp.BasicAuth(user, password)
        self.session: Optional[aiohttp.ClientSession] = None
        self.request_id = 0
        self._connected = False
        
    async def connect(self) -> bool:
        """
        إنشاء اتصال مع عقدة البيتكوين
        """
        try:
            if self.session is None or self.session.closed:
                self.session = aiohttp.ClientSession(auth=self.auth)
            
            # اختبار الاتصال
            result = await self.call("getblockchaininfo")
            if result:
                self._connected = True
                logger.info(f"✅ متصل بعقدة البيتكوين: {self.host}:{self.port}")
                logger.info(f"   Chain: {result.get('chain', 'unknown')}")
                logger.info(f"   Blocks: {result.get('blocks', 0)}")
                logger.info(f"   Difficulty: {result.get('difficulty', 0):,.2f}")
                return True
        except Exception as e:
            logger.error(f"❌ فشل الاتصال بالعقدة: {e}")
            return False
    
    async def disconnect(self):
        """
        إغلاق الاتصال
        """
        if self.session and not self.session.closed:
            await self.session.close()
            self._connected = False
            logger.info("🔌 تم إغلاق الاتصال مع العقدة")
    
    async def call(self, method: str, params: list = None) -> Optional[Dict]:
        """
        إرسال طلب RPC للعقدة
        
        Args:
            method: اسم الدالة RPC
            params: معاملات الدالة
            
        Returns:
            نتيجة الطلب أو None في حالة الخطأ
        """
        if params is None:
            params = []
            
        self.request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self.request_id,
            "method": method,
            "params": params
        }
        
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        try:
            async with self.session.post(
                self.url,
                data=json.dumps(payload),
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    if "error" in data and data["error"]:
                        logger.error(f"RPC Error: {data['error']}")
                        return None
                    return data.get("result")
                else:
                    logger.error(f"HTTP Error: {response.status}")
                    return None
        except asyncio.TimeoutError:
            logger.error("⏱️ انتهت مهلة الطلب RPC")
            return None
        except Exception as e:
            logger.error(f"❌ خطأ في طلب RPC: {e}")
            return None
    
    async def getblocktemplate(self, capabilities: list = None) -> Optional[Dict]:
        """
        جلب قالب الكتلة (Block Template) للتعدين
        
        Args:
            capabilities: قائمة القدرات المدعومة
            
        Returns:
            قالب الكتلة مع جميع البيانات المطلوبة للتعدين
        """
        if capabilities is None:
            capabilities = [
                "coinbasetxn",
                "coinbasevalue",
                "longpoll",
                "workid",
                "segwit"
            ]
        
        template = await self.call("getblocktemplate", [{"capabilities": capabilities}])
        
        if template:
            logger.debug(f"📦 تم جلب قالب الكتلة - الارتفاع: {template.get('height')}")
            logger.debug(f"   الهدف: {template.get('target')}")
            logger.debug(f"   الصعوبة: {template.get('difficulty')}")
        
        return template
    
    async def submitblock(self, block_hex: str) -> Optional[str]:
        """
        إرسال الكتلة المعدنية للشبكة
        
        Args:
            block_hex: الكتلة بصيغة hex
            
        Returns:
            None إذا نجح، أو رسالة خطأ
        """
        result = await self.call("submitblock", [block_hex])
        
        if result is None:
            logger.info("🎉 تم إرسال الكتلة بنجاح!")
            return None
        else:
            logger.error(f"❌ فشل إرسال الكتلة: {result}")
            return result
    
    async def getmininginfo(self) -> Optional[Dict]:
        """
        جلب معلومات التعدين الحالية
        """
        return await self.call("getmininginfo")
    
    async def getnetworkhashps(self, blocks: int = 120) -> Optional[float]:
        """
        حساب معدل الهاش للشبكة
        
        Args:
            blocks: عدد الكتل للحساب (افتراضياً 120 كتلة)
            
        Returns:
            معدل الهاش بالـ H/s
        """
        return await self.call("getnetworkhashps", [blocks])
    
    async def validateaddress(self, address: str) -> Optional[Dict]:
        """
        التحقق من صحة عنوان البيتكوين
        """
        return await self.call("validateaddress", [address])
    
    @property
    def is_connected(self) -> bool:
        """التحقق من حالة الاتصال"""
        return self._connected
    
    @staticmethod
    def double_sha256(data: bytes) -> bytes:
        """حساب Double SHA256"""
        return hashlib.sha256(hashlib.sha256(data).digest()).digest()
    
    @staticmethod
    def block_header_to_hex(template: Dict, nonce: int, extranonce: str = "") -> str:
        """
        تحويل رأس الكتلة إلى صيغة hex
        
        Args:
            template: قالب الكتلة
            nonce: رقم nonce
            extranonce: extranonce إضافي
            
        Returns:
            رأس الكتلة بصيغة hex
        """
        # تحويل القيم إلى bytes بترتيب little-endian
        version = struct.pack("<I", template.get("version", 1))
        prev_hash = bytes.fromhex(template.get("previousblockhash", ""))[::-1]
        merkle_root = bytes.fromhex(template.get("merkleroot", ""))[::-1]
        timestamp = struct.pack("<I", template.get("curtime", int(time.time())))
        bits = bytes.fromhex(template.get("bits", ""))[::-1]
        nonce_bytes = struct.pack("<I", nonce)
        
        header = version + prev_hash + merkle_root + timestamp + bits + nonce_bytes
        return header.hex()


# ========================================
# مثال الاستخدام
# ========================================
async def main():
    """اختبار عميل RPC"""
    
    # إعدادات الاتصال (تعديلها حسب إعدادات عقدتك)
    rpc = BitcoinRPCClient(
        host="127.0.0.1",
        port=8332,
        user="bitcoin",
        password="your_password"
    )
    
    # الاتصال
    if await rpc.connect():
        # جلب معلومات التعدين
        mining_info = await rpc.getmininginfo()
        print(f"Mining Info: {mining_info}")
        
        # جلب قالب الكتلة
        template = await rpc.getblocktemplate()
        if template:
            print(f"Block Template Height: {template.get('height')}")
            print(f"Difficulty: {template.get('difficulty')}")
        
        # إغلاق الاتصال
        await rpc.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
