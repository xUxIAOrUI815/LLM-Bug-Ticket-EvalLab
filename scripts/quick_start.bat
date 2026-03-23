@echo off
REM LLM Bug-Ticket EvalLab - Windows 快速启动脚本

echo ============================================
echo   LLM Bug-Ticket EvalLab - 快速启动
echo ============================================
echo.

REM 检查是否在项目根目录
if not exist "backend" (
    echo 错误: 请在项目根目录运行此脚本
    exit /b 1
)

echo [1/5] 检查 Python 依赖...
cd backend
pip install -r requirements.txt -q

echo [2/5] 检查前端依赖...
cd ..\bug-farm
if not exist "node_modules" (
    echo 安装前端依赖...
    call npm install
)

echo [3/5] 初始化数据库...
cd ..\backend
python -m app.db.init_db create

echo [4/5] 创建冒烟测试数据...
python -m app.db.create_smoke_dataset

echo.
echo ============================================
echo   服务启动指南
echo ============================================
echo.
echo 请在单独的终端窗口中运行以下命令:
echo.
echo 终端 1 - 后端 API:
echo   cd backend ^&^& uvicorn app.main:app --reload --port 8000
echo.
echo 终端 2 - Celery Worker:
echo   cd backend ^&^& celery -A app.worker.celery_app worker --loglevel=info --pool=solo
echo.
echo 终端 3 - 前端:
echo   cd bug-farm ^&^& npm run dev
echo.
echo ============================================
echo   访问地址
echo ============================================
echo   前端: http://localhost:5173
echo   后端: http://localhost:8000
echo   API文档: http://localhost:8000/docs
echo ============================================

pause
