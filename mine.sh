#!/bin/bash
# ============================================
# Bitcoin Mining Pool - Quick Launch Script
# ============================================

echo "🚀 بدء تشغيل حوض تعدين البيتكوين..."
echo "💰 المحفظة: 1LDkwJs9whVa2iTh8LRsThDrCympoM9QXN"
echo ""

cd /home/z/my-project/download/bitcoin_mining_pool

# تثبيت الحزم إذا لم تكن مثبتة
pip install loguru pyyaml aiohttp -q 2>/dev/null

# تشغيل التعدين
python3 mine.py
