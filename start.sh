#!/bin/bash
# ============================================
# Bitcoin Mining Pool - Quick Start Script
# ============================================

set -e

echo "=========================================="
echo "  Bitcoin Mining Pool Setup"
echo "=========================================="

# الألوان
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# التحقق من Python
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}❌ Python3 غير مثبت!${NC}"
    echo "قم بتثبيت Python 3.8+ أولاً"
    exit 1
fi

echo -e "${GREEN}✅ Python3 موجود: $(python3 --version)${NC}"

# إنشاء البيئة الافتراضية
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}📦 إنشاء البيئة الافتراضية...${NC}"
    python3 -m venv venv
fi

# تفعيل البيئة
echo -e "${YELLOW}🔧 تفعيل البيئة الافتراضية...${NC}"
source venv/bin/activate

# تثبيت الحزم
echo -e "${YELLOW}📥 تثبيت الحزم...${NC}"
pip install --upgrade pip
pip install -r requirements.txt

# إنشاء المجلدات المطلوبة
echo -e "${YELLOW}📁 إنشاء المجلدات...${NC}"
mkdir -p logs data

# نسخ ملف الإعدادات إذا لم يكن موجوداً
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}📋 نسخ ملف الإعدادات...${NC}"
    cp .env.example .env
    echo -e "${GREEN}✅ تم إنشاء .env - قم بتعديله بإعداداتك${NC}"
fi

echo ""
echo -e "${GREEN}=========================================="
echo "  ✅ اكتمل الإعداد!"
echo "==========================================${NC}"
echo ""
echo "📝 الخطوات التالية:"
echo "   1. عدّل ملف config/config.yaml بإعدادات عقدتك"
echo "   2. شغّل الخادم: python main.py"
echo ""
echo "🚀 للتشغيل السريع:"
echo "   source venv/bin/activate && python main.py"
echo ""
