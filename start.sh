#!/bin/bash

# Joint Teapot Online 启动脚本

echo "=== Joint Teapot Online 启动脚本 ==="

# 检查Python版本
python_version=$(python3 --version 2>&1)
echo "Python版本: $python_version"

# 检查是否存在虚拟环境
if [ ! -d "venv" ]; then
    echo "创建Python虚拟环境..."
    python3 -m venv venv
fi

# 激活虚拟环境
echo "激活虚拟环境..."
source venv/bin/activate

# 升级pip
echo "升级pip..."
pip install --upgrade pip

# 安装依赖
echo "安装依赖包..."
pip install -r requirements.txt

# 检查环境配置文件
if [ ! -f ".env" ]; then
    echo "警告: .env 文件不存在，请先配置系统参数"
    echo "可以复制 .env.example 作为模板："
    echo "cp .env.example .env"
    echo "然后编辑 .env 文件填入正确的配置参数"
fi

# 创建必要的目录
echo "创建必要的目录..."
mkdir -p uploads repos

# 启动应用
echo "启动Joint Teapot Online..."
echo "访问地址: http://localhost:5001"
echo "按 Ctrl+C 停止服务"
echo ""

python app.py
