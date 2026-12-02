import agent
import recorder

recorder.init_db()
task = "What is the total cost of 3 laptops and 2 mice?"
run_id = agent.run_new(task)
print("Done! Run id:", run_id)