@echo off

echo ========================================
echo DT-GM DQN EXPERIMENT PIPELINE
echo ========================================

echo.
echo 1. DQN EVALUATION
python DT_GM_DQN_evaluation.py
if errorlevel 1 goto error

echo.
echo 2. FIXED VSL 60
python DT_GM_fixed_vsl_60.py
if errorlevel 1 goto error

echo.
echo 3. FIXED VSL 80
python DT_GM_fixed_vsl_80.py
if errorlevel 1 goto error

echo.
echo 4. FIXED VSL 100
python DT_GM_fixed_vsl_100.py
if errorlevel 1 goto error

echo.
echo 5. FIXED VSL 120
python DT_GM_fixed_vsl_120.py
if errorlevel 1 goto error

echo.
echo 6. GENERATING GRAPHS
python generate_results_graphs.py
if errorlevel 1 goto error

echo.
echo ========================================
echo ALL EXPERIMENTS COMPLETED SUCCESSFULLY
echo ========================================
echo.
pause
exit /b

:error
echo.
echo ========================================
echo ERROR: ONE OF THE EXPERIMENTS FAILED
echo ========================================
echo Check the error shown above.
pause