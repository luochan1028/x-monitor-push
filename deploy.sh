#!/bin/bash
# x-monitor-push 一键更新部署脚本
# 在VPS上执行: bash deploy.sh
#
# 功能：
# 1. 从GitHub拉取最新代码（或手动同步）
# 2. 更新 .env 配置（添加新监控账号）
# 3. 重启服务

set -e

INSTALL_DIR="/opt/x-monitor-push"
REPO_URL="https://github.com/luochan1028/x-monitor-push.git"
BRANCH="main"

echo "🚀 x-monitor-push 部署脚本"
echo "================================"

# 1. 检查安装目录
if [ ! -d "$INSTALL_DIR" ]; then
    echo "📁 首次安装，克隆仓库..."
    git clone -b $BRANCH $REPO_URL $INSTALL_DIR
    cd $INSTALL_DIR
else
    echo "📁 更新现有安装..."
    cd $INSTALL_DIR

    # 如果是git仓库，尝试pull
    if [ -d ".git" ]; then
        echo "🔄 拉取最新代码..."
        git pull origin $BRANCH || echo "⚠️ Git pull 失败，继续使用现有代码"
    fi
fi

# 2. 安装依赖
echo "📦 安装Python依赖..."
pip3 install -r requirements.txt --break-system-packages 2>/dev/null || pip3 install -r requirements.txt

# 3. 更新 .env — 添加新监控账号
ENV_FILE="$INSTALL_DIR/.env"
if [ -f "$ENV_FILE" ]; then
    echo "📝 更新 .env 配置..."

    # 备份原配置
    cp "$ENV_FILE" "$ENV_FILE.bak.$(date +%Y%m%d%H%M%S)"

    # 替换 MONITOR_USERS 行
    if grep -q "^MONITOR_USERS=" "$ENV_FILE"; then
        OLD_USERS=$(grep "^MONITOR_USERS=" "$ENV_FILE" | cut -d'=' -f2)
        NEW_USERS="realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick"
        sed -i "s|^MONITOR_USERS=.*|MONITOR_USERS=$NEW_USERS|" "$ENV_FILE"
        echo "✅ MONITOR_USERS 已更新:"
        echo "   旧: $OLD_USERS"
        echo "   新: $NEW_USERS"
    else
        echo "MONITOR_USERS=realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick" >> "$ENV_FILE"
        echo "✅ 已添加 MONITOR_USERS 配置"
    fi
else
    echo "⚠️ 未找到 .env 文件，从模板创建..."
    cp "$INSTALL_DIR/.env.example" "$ENV_FILE"
    echo "❗ 请编辑 $ENV_FILE 填入推送Token后重新运行"
    exit 1
fi

# 4. 初始化数据库目录
mkdir -p "$INSTALL_DIR/data"

# 5. 重启服务
echo "🔄 重启 x-monitor-push 服务..."
if systemctl is-active --quiet x-monitor-push; then
    systemctl restart x-monitor-push
    echo "✅ 服务已重启"
else
    echo "⚠️ 服务未运行，尝试启动..."
    systemctl start x-monitor-push || echo "⚠️ 启动失败，请检查配置"
fi

# 6. 检查状态
echo ""
echo "================================"
echo "📊 服务状态:"
systemctl status x-monitor-push --no-pager -l | head -15

echo ""
echo "📋 当前监控账号:"
grep "^MONITOR_USERS=" "$ENV_FILE"

echo ""
echo "✅ 部署完成！"
echo "   查看日志: journalctl -u x-monitor-push -f"
echo "   手动测试: cd $INSTALL_DIR && python3 main.py --test-push"
