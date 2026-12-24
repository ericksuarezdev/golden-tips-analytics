from app.engine.advanced import calibration

def evaluate_binary_predictions(rows):
    result=calibration(rows)
    result["accuracy_at_0_5"]=result["accuracy"]
    return result
