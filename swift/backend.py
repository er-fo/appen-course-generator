from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import asyncio
from R_A4_fin import course_generation  # Import your existing course_generation function

app = FastAPI()

# Define the expected request data structure
class CourseRequest(BaseModel):
    Subject: str
    Language: str
    Content_Style: str
    Reader_Level: int
    Course_depth: int

@app.post("/generate_course")
async def generate_course(request: CourseRequest):
    # Convert request data into a dictionary for your backend function
    user_inputs = request.dict()
    
    # Create a cancellation event (if you need cancellation in the future)
    cancel_event = asyncio.Event()
    
    # Define a simple progress callback that logs progress to the console.
    def progress_callback(processed, total):
        print(f"Progress: {processed}/{total}")
    
    try:
        # Call your asynchronous course_generation function
        await course_generation(user_inputs, progress_callback, cancel_event)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
    # For this example, assume the generated course is returned or saved.
    # Here, we create a dummy response. You can modify this to return actual content.
    generated_course = {"course": "Your generated course content here."}
    return generated_course

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend:app", host="0.0.0.0", port=8000, reload=True)
