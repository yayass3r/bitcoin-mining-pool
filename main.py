#!/usr/bin/env python3
"""
Bitcoin Mining Pool - Main Server Entry Point
==============================================
نقطة الدخول الرئيسية لحوض تعدين البيتكوين
"""

import asyncio
import signal
import sys
import os
from pathlib import Path

# إضافة مسار المشروع
sys.path.insert(0, str(Path(__file__).parent))

import yaml
from loguru import logger

from core.stratum_server import StratumServer
from core.bitcoin_rpc import BitcoinRPCClient


class MiningPool:
    """
    حوض تعدين البيتكوين الرئيسي
    """
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config = self._load_config(config_path)
        self.stratum_server: StratumServer = None
        self.rpc_client: BitcoinRPCClient = None
        self._running = False
        
        # إعداد السجلات
        self._setup_logging()
    
    def _load_config(self, config_path: str) -> dict:
        """تحميل ملف الإعدادات"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            logger.info(f"✅ تم تحميل الإعدادات من: {config_path}")
            return config
        except FileNotFoundError:
            logger.warning(f"⚠️ ملف الإعدادات غير موجود: {config_path}")
            logger.info("📋 استخدام الإعدادات الافتراضية...")
            return self._default_config()
    
    def _default_config(self) -> dict:
        """الإعدادات الافتراضية"""
        return {
            "pool": {
                "host": "0.0.0.0",
                "port": 3333,
                "diff_minimum": 0.0001,
                "diff_target": 0.001
            },
            "bitcoin": {
                "rpc_host": "127.0.0.1",
                "rpc_port": 8332,
                "rpc_user": "bitcoin",
                "rpc_password": "password"
            },
            "logging": {
                "level": "INFO"
            }
        }
    
    def _setup_logging(self):
        """إعداد نظام السجلات"""
        log_level = self.config.get("logging", {}).get("level", "INFO")
        log_file = self.config.get("logging", {}).get("file", "logs/pool.log")
        
        # إنشاء مجلد السجلات
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        
        # إزالة المعالجات الافتراضية
        logger.remove()
        
        # معالج الطرفية (ملون)
        logger.add(
            sys.stdout,
            level=log_level,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                   "<level>{level: <8}</level> | "
                   "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
                   "<level>{message}</level>",
            colorize=True
        )
        
        # معالج الملف
        logger.add(
            log_file,
            level=log_level,
            rotation="10 MB",
            retention="7 days",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}"
        )
    
    async def start(self):
        """تشغيل حوض التعدين"""
        logger.info("=" * 60)
        logger.info("🚀 Bitcoin Mining Pool - بدء التشغيل")
        logger.info("=" * 60)
        
        self._running = True
        
        # إنشاء عميل RPC
        bitcoin_config = self.config.get("bitcoin", {})
        self.rpc_client = BitcoinRPCClient(
            host=bitcoin_config.get("rpc_host", "127.0.0.1"),
            port=bitcoin_config.get("rpc_port", 8332),
            user=bitcoin_config.get("rpc_user", "bitcoin"),
            password=bitcoin_config.get("rpc_password", "password")
        )
        
        # محاولة الاتصال بالعقدة
        logger.info("🔗 جاري الاتصال بعقدة البيتكوين...")
        rpc_connected = await self.rpc_client.connect()
        
        if not rpc_connected:
            logger.warning("⚠️ لم يتم الاتصال بالعقدة - يعمل الخادم في وضع محلي")
        
        # إنشاء خادم Stratum
        pool_config = self.config.get("pool", {})
        self.stratum_server = StratumServer(
            host=pool_config.get("host", "0.0.0.0"),
            port=pool_config.get("port", 3333),
            rpc_client=self.rpc_client if rpc_connected else None,
            min_difficulty=pool_config.get("diff_minimum", 0.0001),
            target_difficulty=pool_config.get("diff_target", 0.001)
        )
        
        # تشغيل خادم Stratum
        await self.stratum_server.start()
    
    async def stop(self):
        """إيقاف حوض التعدين"""
        logger.info("🛑 جاري إيقاف حوض التعدين...")
        self._running = False
        
        if self.stratum_server:
            await self.stratum_server.stop()
        
        if self.rpc_client:
            await self.rpc_client.disconnect()
        
        logger.info("👋 تم إيقاف حوض التعدين بنجاح")
    
    def print_banner(self):
        """طباعة شعار المشروع"""
        banner = """
╔═══════════════════════════════════════════════════════════╗
║                                                           ║
║     ██████╗ ██╗███╗   ██╗██╗   ██╗██╗███╗   ███╗         ║
║     ██╔══██╗██║████╗  ██║██║   ██║██║████╗ ████║         ║
║     ██████╔╝██║██╔██╗ ██║██║   ██║██║██╔████╔██║         ║
║     ██╔══██╗██║██║╚██╗██║╚██╗ ██╔╝██║██║╚██╔╝██║         ║
║     ██████╔╝██║██║ ╚████║ ╚████╔╝ ██║██║ ╚═╝ ██║         ║
║     ╚═════╝ ╚═╝╚═╝  ╚═══╝  ╚═══╝  ╚═╝╚═╝     ╚═╝         ║
║                                                           ║
║           ██████╗ ██████╗ ██████╗ ███████╗               ║
║           ██╔══██╗██╔══██╗██╔══██╗██╔════╝               ║
║           ██████╔╝██████╔╝██████╔╝█████╗                 ║
║           ██╔═══╝ ██╔═══╝ ██╔═══╝ ██╔══╝                 ║
║           ██║     ██║     ██║     ███████╗               ║
║           ╚═╝     ╚═╝     ╚═╝     ╚══════╝               ║
║                                                           ║
║              Bitcoin Mining Pool Server                   ║
║                    Version 1.0.0                          ║
║                                                           ║
╚═══════════════════════════════════════════════════════════╝
        """
        print(banner)


async def main():
    """الدالة الرئيسية"""
    pool = MiningPool()
    pool.print_banner()
    
    # معالجة إشارات الإيقاف
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("📥 تم استلام إشارة الإيقاف...")
        asyncio.create_task(pool.stop())
    
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)
    
    try:
        await pool.start()
    except KeyboardInterrupt:
        logger.info("⌨️ تم الضغط على Ctrl+C")
    except Exception as e:
        logger.error(f"❌ خطأ: {e}")
    finally:
        await pool.stop()


if __name__ == "__main__":
    asyncio.run(main())
