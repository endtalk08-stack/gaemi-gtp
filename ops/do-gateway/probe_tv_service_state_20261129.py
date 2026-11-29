"""Read-only: TradingView news service state after the stop."""
import subprocess
print(subprocess.run("systemctl show gaemigtp-tradingview-news.service -p ActiveState -p SubState -p Result -p NRestarts -p ExecMainStatus",
                     shell=True, capture_output=True, text=True).stdout.replace("\n", " | "), flush=True)
