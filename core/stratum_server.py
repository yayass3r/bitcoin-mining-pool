"""
Stratum Mining Protocol Server
==============================
خادم بروتوكول Stratum لاستقبال اتصالات أجهزة التعدين
"""

import asyncio
import json
import time
import uuid
from typing import Dict, Optional, Set
from dataclasses import dataclass, field
from loguru import logger
from core.bitcoin_rpc import BitcoinRPCClient


@dataclass
class MinerConnection:
    """بيانات اتصال المعدن"""
    id: str
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    address: str
    connected_at: float = field(default_factory=time.time)
    worker_name: str = ""
    authorized: bool = False
    difficulty: float = 1.0
    shares_submitted: int = 0
    last_activity: float = field(default_factory=time.time)
    
    def update_activity(self):
        """تحديث وقت النشاط الأخير"""
        self.last_activity = time.time()


class StratumServer:
    """
    خادم Stratum لاستقبال اتصالات أجهزة التعدين
    
    البروتوكول المدعوم:
    - mining.subscribe
    - mining.authorize
    - mining.submit
    - mining.configure
    - mining.suggest_difficulty
    """
    
    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 3333,
        rpc_client: BitcoinRPCClient = None,
        min_difficulty: float = 0.0001,
        target_difficulty: float = 0.001
    ):
        self.host = host
        self.port = port
        self.rpc_client = rpc_client
        self.min_difficulty = min_difficulty
        self.target_difficulty = target_difficulty
        
        # قاموس الاتصالات النشطة
        self.connections: Dict[str, MinerConnection] = {}
        
        # قالب الكتلة الحالي
        self.current_job: Optional[Dict] = None
        self.job_id: int = 0
        self.block_template: Optional[Dict] = None
        
        # حالة الخادم
        self._running = False
        self._server: Optional[asyncio.Server] = None
        
        # معلومات الاشتراك
        self.extranonce1 = uuid.uuid4().hex[:8]
        self.extranonce2_size = 4
        
    async def start(self):
        """تشغيل خادم Stratum"""
        try:
            self._running = True
            
            # إنشاء الخادم
            self._server = await asyncio.start_server(
                self._handle_connection,
                self.host,
                self.port
            )
            
            addr = self._server.sockets[0].getsockname()
            logger.info(f"🚀 خادم Stratum يعمل على {addr[0]}:{addr[1]}")
            logger.info(f"   Extranonce1: {self.extranonce1}")
            logger.info(f"   Extranonce2 Size: {self.extranonce2_size}")
            
            # بدء مهمة تحديث القوالب
            asyncio.create_task(self._job_updater())
            
            # بدء قبول الاتصالات
            async with self._server:
                await self._server.serve_forever()
                
        except Exception as e:
            logger.error(f"❌ خطأ في تشغيل الخادم: {e}")
            raise
    
    async def stop(self):
        """إيقاف الخادم"""
        logger.info("🛑 جاري إيقاف خادم Stratum...")
        self._running = False
        
        # إغلاق جميع الاتصالات
        for conn in list(self.connections.values()):
            try:
                conn.writer.close()
                await conn.writer.wait_closed()
            except Exception:
                pass
        
        # إغلاق الخادم
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        
        logger.info("✅ تم إيقاف الخادم")
    
    async def _handle_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter
    ):
        """معالجة اتصال جديد من معدن"""
        addr = writer.get_extra_info('peername')
        conn_id = str(uuid.uuid4())[:8]
        
        # إنشاء سجل الاتصال
        conn = MinerConnection(
            id=conn_id,
            reader=reader,
            writer=writer,
            address=f"{addr[0]}:{addr[1]}"
        )
        self.connections[conn_id] = conn
        
        logger.info(f"🔗 اتصال جديد: {conn.address} (ID: {conn_id})")
        logger.info(f"   إجمالي الاتصالات: {len(self.connections)}")
        
        try:
            # حلقة قراءة الرسائل
            buffer = ""
            while self._running:
                try:
                    data = await asyncio.wait_for(
                        reader.read(4096),
                        timeout=300  # 5 دقائق timeout
                    )
                    
                    if not data:
                        logger.info(f"🔌 انقطع اتصال: {conn.address}")
                        break
                    
                    buffer += data.decode('utf-8', errors='ignore')
                    conn.update_activity()
                    
                    # معالجة الرسائل (مفصولة بـ \n)
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        if line.strip():
                            await self._handle_message(conn, line.strip())
                            
                except asyncio.TimeoutError:
                    logger.warning(f"⏱️ انتهت مهلة الاتصال: {conn.address}")
                    break
                except ConnectionError:
                    logger.info(f"🔌 تم قطع الاتصال: {conn.address}")
                    break
                    
        except Exception as e:
            logger.error(f"❌ خطأ في معالجة الاتصال {conn.address}: {e}")
        finally:
            # تنظيف الاتصال
            if conn_id in self.connections:
                del self.connections[conn_id]
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            
            logger.info(f"👋 تم إغلاق اتصال: {conn.address}")
            logger.info(f"   إجمالي الاتصالات: {len(self.connections)}")
    
    async def _handle_message(self, conn: MinerConnection, message: str):
        """معالجة رسالة Stratum الواردة"""
        try:
            data = json.loads(message)
            
            # استخراج معلومات الطلب
            msg_id = data.get("id")
            method = data.get("method", "")
            params = data.get("params", [])
            
            logger.debug(f"📨 {conn.address} -> {method}")
            
            # توجيه الرسالة للدالة المناسبة
            handler = self._get_handler(method)
            if handler:
                response = await handler(conn, msg_id, params)
                if response:
                    await self._send_response(conn, response)
            else:
                logger.warning(f"⚠️ طريقة غير معروفة: {method}")
                if msg_id is not None:
                    await self._send_error(conn, msg_id, 20, "Method not found")
                    
        except json.JSONDecodeError:
            logger.error(f"❌ خطأ في تحليل JSON: {message[:100]}")
        except Exception as e:
            logger.error(f"❌ خطأ في معالجة الرسالة: {e}")
    
    def _get_handler(self, method: str):
        """الحصول على دالة معالجة الطريقة"""
        handlers = {
            "mining.subscribe": self._handle_subscribe,
            "mining.authorize": self._handle_authorize,
            "mining.submit": self._handle_submit,
            "mining.configure": self._handle_configure,
            "mining.suggest_difficulty": self._handle_suggest_difficulty,
            "mining.ping": self._handle_ping,
        }
        return handlers.get(method)
    
    # ========================================
    # معالجات أوامر Stratum
    # ========================================
    
    async def _handle_subscribe(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Dict:
        """
        معالجة طلب الاشتراك
        
        Response format:
        [
            [
                ["mining.set_difficulty", "subscription_id"],
                ["mining.notify", "job_id"]
            ],
            extranonce1,
            extranonce2_size
        ]
        """
        logger.info(f"📥 اشتراك من: {conn.address}")
        
        # تعيين صعوبة مبدئية
        conn.difficulty = self.target_difficulty
        
        return {
            "id": msg_id,
            "result": [
                [
                    ["mining.set_difficulty", conn.id],
                    ["mining.notify", f"job_{self.job_id}"]
                ],
                self.extranonce1,
                self.extranonce2_size
            ],
            "error": None
        }
    
    async def _handle_authorize(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Dict:
        """
        معالجة طلب التفويض
        
        params: [worker_name, password]
        """
        if len(params) >= 1:
            conn.worker_name = params[0]
            conn.authorized = True
            
            logger.info(f"✅ تم تفويض العامل: {conn.worker_name} @ {conn.address}")
            
            # إرسال صعوبة
            await self._send_difficulty(conn)
            
            # إرسال مهمة فورية
            if self.current_job:
                await self._send_job(conn)
            
            return {
                "id": msg_id,
                "result": True,
                "error": None
            }
        else:
            return {
                "id": msg_id,
                "result": False,
                "error": [24, "Unauthorized worker", None]
            }
    
    async def _handle_submit(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Dict:
        """
        معالجة إرسال شير (Share)
        
        params: [worker_name, job_id, extranonce2, ntime, nonce]
        """
        if not conn.authorized:
            return {
                "id": msg_id,
                "result": False,
                "error": [24, "Not authorized", None]
            }
        
        if len(params) < 5:
            return {
                "id": msg_id,
                "result": False,
                "error": [22, "Invalid params", None]
            }
        
        worker_name, job_id, extranonce2, ntime, nonce = params[:5]
        
        # التحقق من صحة الشير
        is_valid, is_block = await self._validate_share(
            conn, job_id, extranonce2, ntime, nonce
        )
        
        conn.shares_submitted += 1
        
        if is_block:
            logger.success(f"🎉 كتلة جديدة! {conn.worker_name} @ {conn.address}")
            # إرسال الكتلة للشبكة
            await self._submit_block(job_id, extranonce2, ntime, nonce)
            return {
                "id": msg_id,
                "result": True,
                "error": None
            }
        elif is_valid:
            logger.info(f"✓ شير صحيح: {conn.worker_name} (#{conn.shares_submitted})")
            return {
                "id": msg_id,
                "result": True,
                "error": None
            }
        else:
            logger.warning(f"✗ شير غير صحيح: {conn.worker_name}")
            return {
                "id": msg_id,
                "result": False,
                "error": [23, "Invalid share", None]
            }
    
    async def _handle_configure(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Dict:
        """معالجة تكوين المعدن"""
        logger.debug(f"⚙️ تكوين من: {conn.address} - {params}")
        
        # إرجاع القدرات المدعومة
        return {
            "id": msg_id,
            "result": {
                "version-rolling": True,
                "minimum-difficulty": self.min_difficulty
            },
            "error": None
        }
    
    async def _handle_suggest_difficulty(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Optional[Dict]:
        """معالجة اقتراح الصعوبة"""
        if len(params) >= 1:
            suggested_diff = float(params[0])
            # تطبيق الصعوبة المقترحة إذا كانت ضمن النطاق
            if suggested_diff >= self.min_difficulty:
                conn.difficulty = suggested_diff
                logger.info(f"📊 تم ضبط الصعوبة: {conn.worker_name} -> {suggested_diff}")
        return None  # لا يوجد رد مطلوب
    
    async def _handle_ping(
        self,
        conn: MinerConnection,
        msg_id: int,
        params: list
    ) -> Dict:
        """معالجة ping"""
        return {
            "id": msg_id,
            "result": "pong",
            "error": None
        }
    
    # ========================================
    # وظائف الإرسال
    # ========================================
    
    async def _send_response(self, conn: MinerConnection, response: Dict):
        """إرسال رد للعميل"""
        try:
            message = json.dumps(response) + "\n"
            conn.writer.write(message.encode('utf-8'))
            await conn.writer.drain()
        except Exception as e:
            logger.error(f"❌ خطأ في الإرسال: {e}")
    
    async def _send_error(self, conn: MinerConnection, msg_id: int, code: int, message: str):
        """إرسال رسالة خطأ"""
        response = {
            "id": msg_id,
            "result": None,
            "error": [code, message, None]
        }
        await self._send_response(conn, response)
    
    async def _send_difficulty(self, conn: MinerConnection):
        """إرسال أمر ضبط الصعوبة"""
        notification = {
            "id": None,
            "method": "mining.set_difficulty",
            "params": [conn.difficulty]
        }
        await self._send_response(conn, notification)
    
    async def _send_job(self, conn: MinerConnection):
        """إرسال مهمة تعدين للعميل"""
        if not self.current_job:
            return
        
        job = self.current_job
        notification = {
            "id": None,
            "method": "mining.notify",
            "params": [
                job["job_id"],
                job["prev_hash"],
                job["coinbase1"],
                job["coinbase2"],
                job["merkle_branch"],
                job["version"],
                job["nbits"],
                job["ntime"],
                True  # clean_jobs
            ]
        }
        await self._send_response(conn, notification)
    
    # ========================================
    # وظائف المهام
    # ========================================
    
    async def _job_updater(self):
        """تحديث قوالب الكتل بشكل دوري"""
        logger.info("🔄 بدء مهمة تحديث القوالب...")
        
        while self._running:
            try:
                if self.rpc_client and self.rpc_client.is_connected:
                    template = await self.rpc_client.getblocktemplate()
                    if template:
                        await self._update_job(template)
                
                # تحديث كل 30 ثانية
                await asyncio.sleep(30)
                
            except Exception as e:
                logger.error(f"❌ خطأ في تحديث القالب: {e}")
                await asyncio.sleep(5)
    
    async def _update_job(self, template: Dict):
        """تحديث المهمة الحالية"""
        self.job_id += 1
        self.block_template = template
        
        # تحويل القالب لصيغة Stratum
        self.current_job = {
            "job_id": f"job_{self.job_id}",
            "prev_hash": template.get("previousblockhash", ""),
            "coinbase1": self._build_coinbase1(template),
            "coinbase2": self._build_coinbase2(template),
            "merkle_branch": self._get_merkle_branches(template),
            "version": format(template.get("version", 1), '08x'),
            "nbits": template.get("bits", ""),
            "ntime": format(template.get("curtime", int(time.time())), '08x'),
            "height": template.get("height", 0),
            "difficulty": template.get("difficulty", 0)
        }
        
        logger.info(f"📦 مهمة جديدة: #{self.job_id} - الارتفاع: {self.current_job['height']}")
        
        # إرسال المهمة لجميع الاتصالات المصرح لها
        for conn in list(self.connections.values()):
            if conn.authorized:
                try:
                    await self._send_job(conn)
                except Exception:
                    pass
    
    def _build_coinbase1(self, template: Dict) -> str:
        """بناء الجزء الأول من coinbase"""
        # تبسيط: إرجاع بيانات placeholder
        # في الإنتاج الفعلي، يجب بناء coinbase transaction حقيقية
        return "01000000010000000000000000000000000000000000000000000000000000000000000000ffffffff"
    
    def _build_coinbase2(self, template: Dict) -> str:
        """بناء الجزء الثاني من coinbase"""
        return "ffffffff"
    
    def _get_merkle_branches(self, template: Dict) -> list:
        """الحصول على فروع Merkle"""
        transactions = template.get("transactions", [])
        return [tx.get("hash", "") for tx in transactions[:10]]  # أول 10 معاملات
    
    async def _validate_share(
        self,
        conn: MinerConnection,
        job_id: str,
        extranonce2: str,
        ntime: str,
        nonce: str
    ) -> tuple:
        """
        التحقق من صحة الشير
        
        Returns:
            (is_valid, is_block)
        """
        # في الإنتاج الفعلي، يجب:
        # 1. إعادة بناء رأس الكتلة
        # 2. حساب hash
        # 3. مقارنة مع target
        
        # تبسيط: قبول جميع الشيرات
        # للإنتاج: تنفيذ التحقق الفعلي
        return (True, False)
    
    async def _submit_block(
        self,
        job_id: str,
        extranonce2: str,
        ntime: str,
        nonce: str
    ):
        """إرسال الكتلة المعدنية للشبكة"""
        if self.rpc_client and self.rpc_client.is_connected:
            # بناء الكتلة وإرسالها
            # في الإنتاج الفعلي: بناء الكتلة كاملة
            logger.info("📤 جاري إرسال الكتلة للشبكة...")
    
    # ========================================
    # إحصائيات
    # ========================================
    
    def get_stats(self) -> Dict:
        """الحصول على إحصائيات الخادم"""
        total_shares = sum(c.shares_submitted for c in self.connections.values())
        
        return {
            "connections": len(self.connections),
            "authorized": sum(1 for c in self.connections.values() if c.authorized),
            "total_shares": total_shares,
            "current_job": self.job_id,
            "current_height": self.current_job.get("height", 0) if self.current_job else 0,
            "difficulty": self.current_job.get("difficulty", 0) if self.current_job else 0
        }
