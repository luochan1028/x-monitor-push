#!/bin/bash
# ============================================================
# x-monitor-push VPS手动更新脚本
# 在VPS上执行: bash update-vps.sh
#
# 此脚本会将以下更新同步到VPS:
# - 新增6个监控账号 (CathieDWood, saylor, VitalikButerin, cz_binance, PeterNavarro45, HowardLutnick)
# - 智能分析模块新增"加密持仓"高优分类 + "监管"中优分类
# - 推送模板支持真实姓名显示
# ============================================================

set -e
INSTALL_DIR="/opt/x-monitor-push"

echo "🚀 开始更新 x-monitor-push ..."
cd "$INSTALL_DIR"

# 1. 更新 .env
echo "📝 更新监控账号配置..."
cp .env ".env.bak.$(date +%Y%m%d%H%M%S)"
sed -i 's|^MONITOR_USERS=.*|MONITOR_USERS=realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick|' .env
echo "✅ MONITOR_USERS 已更新"

# 2. 更新 poller.py — 添加 USERNAME_MAP
echo "📄 更新 poller.py..."
python3 -c "
import re

with open('poller.py', 'r') as f:
    content = f.read()

# 添加 USERNAME_MAP（如果不存在）
if 'USERNAME_MAP' not in content:
    map_code = '''
# 用户名 → 真实姓名映射（推送展示用）
USERNAME_MAP = {
    \"realdonaldtrump\": \"唐纳德·特朗普\",
    \"elonmusk\": \"埃隆·马斯克\",
    \"justinsuntron\": \"孙宇晨\",
    \"cathiedwood\": \"Cathie Wood\",
    \"saylor\": \"Michael Saylor\",
    \"vitalikbuterin\": \"Vitalik Buterin\",
    \"cz_binance\": \"赵长鹏 CZ\",
    \"peternavarro45\": \"Peter Navarro\",
    \"howardlutnick\": \"Howard Lutnick\",
    \"brian_armstrong\": \"Brian Armstrong\",
    \"cryptohayes\": \"Arthur Hayes\",
    \"balajis\": \"Balaji Srinivasan\",
    \"100trillionusd\": \"PlanB\",
    \"apompliano\": \"Anthony Pompliano\",
}

'''
    content = content.replace(
        'def fetch_all_monitored',
        map_code + 'def fetch_all_monitored'
    )
    with open('poller.py', 'w') as f:
        f.write(content)
    print('  ✅ USERNAME_MAP 已添加')
else:
    print('  ⏭️ USERNAME_MAP 已存在，跳过')
"

# 3. 更新 analyzer.py — 添加新分类
echo "📄 更新 analyzer.py..."
python3 -c "
with open('analyzer.py', 'r') as f:
    content = f.read()

# 添加'加密持仓'高优先级分类
if '加密持仓' not in content:
    content = content.replace(
        '\"ban on\"],\n}',
        '\"ban on\"],\n    \"加密持仓\": [\"buy bitcoin\", \"sell bitcoin\", \"bitcoin purchase\", \"btc purchase\",\n                \"acquired btc\", \"microstrategy bought\", \"digital gold\",\n                \"bitcoin reserve\", \"strategic reserve\", \"digital asset stockpile\"],\n}'
    )
    print('  ✅ 高优先级新增加密持仓分类')

# 添加'监管'中优先级分类
if '监管' not in content:
    content = content.replace(
        '\"ipo\"],\n}',
        '\"ipo\"],\n    \"监管\": [\"sec\", \"regulation\", \"regulatory\", \"compliance\", \"enforcement\",\n            \"litigation\", \"subpoena\", \"registration\", \"license\", \"approval\",\n            \"etf approval\", \"spot etf\", \"classified\", \"unregistered\"],\n}'
    )
    print('  ✅ 中优先级新增监管分类')

# 添加板块映射
if 'buy bitcoin' not in content:
    content = content.replace(
        '\"ipo\": [\"券商\", \"次新股\"],\n}',
        '\"ipo\": [\"券商\", \"次新股\"],\n    \"buy bitcoin\": [\"区块链\", \"数字货币\"],\n    \"bitcoin purchase\": [\"区块链\", \"数字货币\"],\n    \"digital gold\": [\"黄金\", \"区块链\"],\n    \"bitcoin reserve\": [\"区块链\", \"数字货币\"],\n    \"strategic reserve\": [\"黄金\", \"数字货币\"],\n    \"digital asset stockpile\": [\"区块链\", \"数字货币\"],\n    \"sec\": [\"券商\", \"数字货币\"],\n    \"etf approval\": [\"券商\", \"数字货币\", \"区块链\"],\n    \"spot etf\": [\"券商\", \"数字货币\", \"区块链\"],\n    \"regulation\": [\"数字货币\", \"互联网\"],\n    \"regulatory\": [\"数字货币\", \"互联网\"],\n    \"compliance\": [\"数字货币\", \"金融IT\"],\n}'
    )
    print('  ✅ 板块映射已扩展')

with open('analyzer.py', 'w') as f:
    f.write(content)
"

# 4. 更新 pusher.py — 支持真实姓名显示
echo "📄 更新 pusher.py..."
python3 -c "
with open('pusher.py', 'r') as f:
    content = f.read()

# 导入 USERNAME_MAP
if 'USERNAME_MAP' not in content:
    content = content.replace(
        'from poller import TweetItem',
        'from poller import TweetItem, USERNAME_MAP'
    )
    print('  ✅ 导入 USERNAME_MAP')

# 添加 display_name 变量
if 'display_name' not in content:
    content = content.replace(
        '    # 兼容旧接口：如果传入 str，转为 AnalysisResult',
        '    # 获取显示名：真实姓名（如果有映射）\n    display_name = USERNAME_MAP.get(tweet.username.lower(), f\"@{tweet.username}\")\n\n    # 兼容旧接口：如果传入 str，转为 AnalysisResult'
    )
    print('  ✅ 添加 display_name 逻辑')

# 更新模板变量
if '\"display_name\"' not in content and \"'display_name'\" not in content:
    content = content.replace(
        '\"push_time\": push_time,',
        '\"push_time\": push_time,\n        \"display_name\": display_name,'
    )
    print('  ✅ 模板变量添加 display_name')

# 更新WxPusher模板中的用户名显示
content = content.replace(
    '<h3>@{{ tweet.username }}</h3>\n                <p>{{ tweet.published }}</p>',
    '<h3>{{ display_name }}</h3>\n                <p>@{{ tweet.username }} · {{ tweet.published }}</p>'
)

# 更新Markdown模板中的用户名显示
content = content.replace(
    '**@{{ tweet.username }}** 发布了新帖文',
    '**{{ display_name }}** (@{{ tweet.username }}) 发布了新帖文'
)

# 更新推送标题
content = content.replace(
    'f\"{title_prefix} {category_label}@{tweet.username}: {display_title[:50]}\"',
    'f\"{title_prefix} {category_label}{display_name}: {display_title[:50]}\"'
)

with open('pusher.py', 'w') as f:
    f.write(content)
print('  ✅ 推送模板更新完成')
"

# 5. 验证
echo ""
echo "🔍 验证更新..."
python3 -c "
import sys
sys.path.insert(0, '.')
from poller import USERNAME_MAP
from analyzer import HIGH_PRIORITY_KEYWORDS, MEDIUM_PRIORITY_KEYWORDS, SECTOR_MAP
print(f'  USERNAME_MAP: {len(USERNAME_MAP)} entries ✅')
print(f'  HIGH categories: {list(HIGH_PRIORITY_KEYWORDS.keys())} ✅')
print(f'  MEDIUM categories: {list(MEDIUM_PRIORITY_KEYWORDS.keys())} ✅')
print(f'  SECTOR_MAP: {len(SECTOR_MAP)} entries ✅')
"

# 6. 重启服务
echo ""
echo "🔄 重启服务..."
systemctl restart x-monitor-push
sleep 2
if systemctl is-active --quiet x-monitor-push; then
    echo "✅ 服务重启成功！"
else
    echo "❌ 服务重启失败，请检查日志: journalctl -u x-monitor-push -n 50"
fi

echo ""
echo "📋 当前监控账号:"
grep "^MONITOR_USERS=" .env
echo ""
echo "✅ 全部更新完成！"
echo "   查看日志: journalctl -u x-monitor-push -f"
echo "   手动测试: cd $INSTALL_DIR && python3 main.py --test-push"
