@echo off
chcp 65001 >nul
echo ========================================
echo   IoT Sensor Monitor — Setup
echo ========================================
echo.

echo [1/4] Creating virtual environment...
python -m venv venv
call venv\Scripts\activate.bat

echo [2/4] Installing MCP server dependencies...
pip install -r mcp-server\requirements.txt

echo [3/4] Installing MCP client dependencies...
pip install -r mcp-client\requirements.txt

echo [3b/4] Installing simulator dependencies...
pip install -r simulator\requirements.txt

echo.
echo [4/4] Configuration...
if not exist .env (
    copy .env.example .env
    echo .env file created. Remember to set your GROQ_API_KEY and MQTT_BROKER.
)

echo.
echo ========================================
echo   Setup complete!
echo ========================================
echo.
echo To get started (3 terminals):
echo   1. Activate the environment:  venv\Scripts\activate
echo   2. Start the simulator:       python simulator\simulator.py
echo   3. Start the MCP server:      python mcp-server\server.py
echo   4. Start the LLM client:      python mcp-client\client.py
echo.
pause
