# RTL-to-GDS agent, v0

Status: the agent's logic is tested with fake tools only. It has not yet run a real flow.

## Run it (Linux or WSL with Docker)
From this folder:

    docker run --rm -it -v "$PWD":/work -w /work openroad/orfs:latest bash
    apt-get update && apt-get install -y iverilog
    python3 agent.py

`python3 test_agent.py` checks the gate and retry logic without any chip tools.

## Not covered yet
LVS, multiple timing corners, RTL fixing, UART and RISC-V designs.
