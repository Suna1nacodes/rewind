import sys
import agent
import recorder

recorder.init_db()
run_id = int(sys.argv[1])
step = int(sys.argv[2])
new_output = sys.argv[3]
new_run = agent.fork(run_id, step, new_output)
print("Forked! New run id:", new_run)