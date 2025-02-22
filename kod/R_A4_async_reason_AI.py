import os
import datetime
import json
import logging
import asyncio
import aiofiles  # Asynchronous file operations
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

from openai import OpenAI

# --------------------------
# Logging and OpenAI Setup
# --------------------------
logging.basicConfig(filename='error.log', level=logging.ERROR, 
                    format='%(asctime)s %(levelname)s: %(message)s')

OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
if not OPENAI_API_KEY:
    raise ValueError("The OpenAI API key must be provided.")

client = OpenAI(api_key=OPENAI_API_KEY)

# --------------------------
# Asynchronous Utility Functions
# --------------------------
async def read_file_async(file_path):
    try:
        async with aiofiles.open(file_path, 'r', encoding='utf-8') as file:
            return await file.read()
    except Exception as e:
        logging.error(f"Error reading file {file_path}: {e}")
        print(f"Error reading file {file_path}. Check error.log for details.")
        return None

async def save_file_async(content, output_path):
    try:
        async with aiofiles.open(output_path, 'w', encoding='utf-8') as file:
            await file.write(content)
        print(f"File saved: {output_path}")
        return output_path
    except Exception as e:
        logging.error(f"Error saving file {output_path}: {e}")
        print(f"Error saving file {output_path}. Check error.log for details.")
        return None

async def call_openai_api(system_prompt, user_prompt):
    try:
        print("Calling OpenAI API...")
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
        print("API call successful.")
        return response.choices[0].message.content
    except Exception as e:
        logging.error(f"OpenAI API error: {e}")
        print("Error calling OpenAI API. Check error.log for details.")
        return None

def replace_placeholders(content, user_inputs):
    for placeholder, value in user_inputs.items():
        content = content.replace(f'[{placeholder}]', str(value))
    return content

def sanitize_filename(name):
    return "".join(c for c in name if c.isalnum() or c in (" ", "_", "-")).rstrip()

async def create_directory_async(directory_path):
    try:
        await asyncio.to_thread(os.makedirs, directory_path, exist_ok=True)
        return directory_path
    except Exception as e:
        logging.error(f"Error creating directory {directory_path}: {e}")
        print(f"Error creating directory {directory_path}. Check error.log for details.")
        return None

# --------------------------
# Core Course Generation Functions
# --------------------------
async def compute_automatic_placeholders(subject, reader_level, course_depth, content_style, language, course_folder, system_prompt_path, user_prompt_path):
    system_prompt = await read_file_async(system_prompt_path)
    if system_prompt is None:
        print("Failed to read the system prompt file.")
        return None, None

    user_prompt_template = await read_file_async(user_prompt_path)
    if user_prompt_template is None:
        print("Failed to read the user prompt file.")
        return None, None

    user_prompt = replace_placeholders(user_prompt_template, {
         "Subject": subject,
         "Reader_Level": reader_level,
         "Course_depth": course_depth,
         "Content_Style": content_style,
         "Language": language
    })

    auto_prompt_text = "System Prompt:\n" + system_prompt + "\n\nUser Prompt:\n" + user_prompt
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    auto_prompt_file = os.path.join(course_folder, f"AutoPlaceholderPrompt_{timestamp}.txt")
    await save_file_async(auto_prompt_text, auto_prompt_file)
    
    response_text = await call_openai_api(system_prompt, user_prompt)
    try:
        computed_values = json.loads(response_text)
    except Exception as e:
        logging.error(f"Failed to parse computed placeholders JSON: {e}")
        computed_values = None
        
    return computed_values, auto_prompt_file

async def process_micro_lesson(major_folder, micro_lesson, user_inputs, content_prompt_file, question_prompt_file, timestamp, cancel_event):
    if cancel_event.is_set():
        return

    micro_title = sanitize_filename(micro_lesson.get("microLessonTitle", "MicroLesson"))
    print(f"Processing Micro Lesson: {micro_title}")

    micro_folder = os.path.join(major_folder, micro_title)
    await create_directory_async(micro_folder)
    
    content_prompt = await read_file_async(content_prompt_file)
    if content_prompt is None:
        print(f"Could not read content prompt file. Skipping {micro_title}.")
        return
        
    content_prompt_modified = replace_placeholders(content_prompt, user_inputs)
    micro_lesson_title = micro_lesson.get("microLessonTitle", micro_title)
    content_prompt_modified = content_prompt_modified.replace("[Micro Lesson Title]", micro_lesson_title)
    
    content_prompt_saved = os.path.join(micro_folder, f"ContentPrompt_{micro_title}_{timestamp}.txt")
    await save_file_async(content_prompt_modified, content_prompt_saved)
    
    system_prompt_content = (
        "You are an expert curriculum designer. Generate detailed, engaging, and educational content "
        "for the micro lesson as per the instructions in the prompt. Return the content in valid JSON format."
    )
    micro_content_response = await call_openai_api(system_prompt_content, content_prompt_modified)
    if micro_content_response is None:
        print(f"Error generating content for {micro_title}. Skipping this micro lesson.")
        return
    
    micro_file_path = os.path.join(micro_folder, f"{micro_title}_{timestamp}.json")
    await save_file_async(micro_content_response, micro_file_path)
    
    question_prompt = await read_file_async(question_prompt_file)
    if question_prompt is None:
        print(f"Could not read question prompt file. Skipping question generation for {micro_title}.")
        return
        
    question_prompt_modified = replace_placeholders(question_prompt, user_inputs)
    
    micro_content = await read_file_async(micro_file_path)
    if micro_content is None:
        print(f"Error reading micro lesson content for {micro_title}. Skipping question generation.")
        return
    
    question_prompt_modified += "\n\nMicro Lesson Content:\n" + micro_content
    question_prompt_saved = os.path.join(micro_folder, f"QuestionPrompt_{micro_title}_{timestamp}.txt")
    await save_file_async(question_prompt_modified, question_prompt_saved)
    
    system_prompt_questions = (
        "You are an expert educator. Using the prompt provided, generate a set of multiple-choice questions "
        "based solely on the attached micro lesson content. Ensure there are exactly four options for each question, "
        "with one marked as correct. Return the questions in valid JSON format as specified."
    )
    questions_response = await call_openai_api(system_prompt_questions, question_prompt_modified)
    if questions_response is None:
        print(f"Error generating questions for {micro_title}. Skipping question generation.")
        return
    
    questions_file_path = os.path.join(micro_folder, f"Questions_{micro_title}_{timestamp}.json")
    await save_file_async(questions_response, questions_file_path)
    print(f"Saved questions for '{micro_title}'\n")

async def course_generation(user_inputs, progress_callback, cancel_event):
    # Define base paths for prompts and outputs (adjust these paths as needed)
    base_folder = r"C:\Users\erikf\Desktop\Appen\Base prompts"
    outline_prompt_file = os.path.join(base_folder, "Prompt Base – Outline-2.txt")
    content_prompt_file = os.path.join(base_folder, "Prompt Base – Content.txt")
    question_prompt_file = os.path.join(base_folder, "Prompt Base – Question.txt")
    course_outputs_root = r"C:\Users\erikf\Desktop\Appen\Course_outputs"
    
    reasoning_system_prompt_file = os.path.join(base_folder, "System prompt - Reason replacer.txt")
    reasoning_user_prompt_file = os.path.join(base_folder, "Prompt Base - Reason replacer.txt")

    # Create course folder based on subject
    course_folder_name = sanitize_filename(user_inputs.get("Subject", "Course"))
    course_folder = os.path.join(course_outputs_root, course_folder_name)
    await create_directory_async(course_folder)
    print(f"Course folder created: {course_folder}\n")
    
    # Compute automated placeholders
    computed_placeholders, auto_prompt_file = await compute_automatic_placeholders(
        subject=user_inputs["Subject"],
        reader_level=user_inputs["Reader_Level"],
        course_depth=user_inputs["Course_depth"],
        content_style=user_inputs["Content_Style"],
        language=user_inputs["Language"],
        course_folder=course_folder,
        system_prompt_path=reasoning_system_prompt_file,
        user_prompt_path=reasoning_user_prompt_file
    )
    
    if computed_placeholders:
        user_inputs.update(computed_placeholders)
        print("Combined placeholder values:")
        print(json.dumps(user_inputs, indent=2), "\n")
    else:
        print("Failed to compute automated placeholders.")
        return
    
    # Save modified outline prompt.
    outline_prompt = await read_file_async(outline_prompt_file)
    if outline_prompt is None:
        print("Failed to read outline prompt file. Exiting.")
        return
        
    modified_outline_prompt = replace_placeholders(outline_prompt, user_inputs)
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    outline_prompt_saved = os.path.join(course_folder, f"OutlinePrompt_{timestamp}.txt")
    await save_file_async(modified_outline_prompt, outline_prompt_saved)

    # Generate course outline.
    system_prompt_outline = (
        "You are a curriculum design specialist who creates personalized micro-learning courses. "
        "Generate a concise course outline in valid JSON format based on the provided prompt."
    )
    print("Generating course outline...\n")
    outline_response = await call_openai_api(system_prompt_outline, modified_outline_prompt)
    if outline_response is None:
        print("Failed to generate course outline.")
        return

    try:
        course_outline = json.loads(outline_response)
    except Exception as e:
        logging.error(f"Failed to parse course outline JSON: {e}")
        print("Error parsing course outline JSON.")
        return

    # Determine total number of micro lessons for progress reporting.
    total_micro_lessons = 0
    for major_lesson in course_outline.get("courseOutline", []):
        total_micro_lessons += len(major_lesson.get("microLessons", []))
    processed_micro_lessons = 0

    # Process each major lesson and its micro lessons.
    for major_lesson in course_outline.get("courseOutline", []):
        if cancel_event.is_set():
            break
        major_title = sanitize_filename(major_lesson.get("majorLessonTitle", "MajorLesson"))
        major_folder = os.path.join(course_folder, major_title)
        await create_directory_async(major_folder)
        print(f"Processing Major Lesson: {major_title}\n")

        micro_lessons = major_lesson.get("microLessons", [])
        for micro_lesson in micro_lessons:
            if cancel_event.is_set():
                break
            await process_micro_lesson(major_folder, micro_lesson, user_inputs,
                                       content_prompt_file, question_prompt_file,
                                       timestamp, cancel_event)
            processed_micro_lessons += 1
            progress_callback(processed_micro_lessons, total_micro_lessons)
    
    if cancel_event.is_set():
        print("\nCourse generation canceled by user.")
    else:
        print("\nCourse generation completed successfully.")

# --------------------------
# Tkinter GUI Application
# --------------------------
class CourseGeneratorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Course Generator")
        self.root.geometry("500x400")
        
        # Variables for user inputs
        self.subject = tk.StringVar()
        self.reader_level = tk.IntVar(value=5)
        self.course_depth = tk.IntVar(value=5)
        self.content_style = tk.StringVar()
        self.language = tk.StringVar()
        
        # Cancellation flag (threading.Event)
        self.cancel_flag = threading.Event()
        
        # Build UI
        self.build_input_form()
    
    def build_input_form(self):
        self.clear_frame()
        frame = tk.Frame(self.root)
        frame.pack(pady=20)
        
        tk.Label(frame, text="Enter Course Subject:").grid(row=0, column=0, sticky="w")
        tk.Entry(frame, textvariable=self.subject, width=40).grid(row=0, column=1, pady=5)
        
        tk.Label(frame, text="Reader Level (1-10):").grid(row=1, column=0, sticky="w")
        tk.Scale(frame, from_=1, to=10, orient="horizontal", variable=self.reader_level).grid(row=1, column=1, pady=5)
        
        tk.Label(frame, text="Course Depth (1-10):").grid(row=2, column=0, sticky="w")
        tk.Scale(frame, from_=1, to=10, orient="horizontal", variable=self.course_depth).grid(row=2, column=1, pady=5)
        
        tk.Label(frame, text="Content Style:").grid(row=3, column=0, sticky="w")
        tk.Entry(frame, textvariable=self.content_style, width=40).grid(row=3, column=1, pady=5)
        
        tk.Label(frame, text="Language:").grid(row=4, column=0, sticky="w")
        tk.Entry(frame, textvariable=self.language, width=40).grid(row=4, column=1, pady=5)
        
        tk.Button(frame, text="Generate Course", command=self.start_generation).grid(row=5, column=0, columnspan=2, pady=20)
    
    def build_progress_screen(self):
        self.clear_frame()
        self.progress_label = tk.Label(self.root, text="Course Generation Progress:")
        self.progress_label.pack(pady=10)
        
        self.progress_bar = ttk.Progressbar(self.root, orient="horizontal", length=400, mode="determinate")
        self.progress_bar.pack(pady=10)
        self.progress_bar["maximum"] = 100
        
        self.cancel_button = tk.Button(self.root, text="Cancel Generation", command=self.cancel_generation)
        self.cancel_button.pack(pady=10)
    
    def clear_frame(self):
        for widget in self.root.winfo_children():
            widget.destroy()
    
    def update_progress(self, processed, total):
        percent = (processed / total) * 100 if total else 100
        self.progress_bar["value"] = percent
        self.progress_label.config(text=f"Processed {processed} out of {total} micro lessons ({percent:.1f}%)")
    
    def cancel_generation(self):
        self.cancel_flag.set()
        messagebox.showwarning("Cancelled", "Course generation has been cancelled!")
    
    def start_generation(self):
        # Validate inputs
        if not self.subject.get() or not self.content_style.get() or not self.language.get():
            messagebox.showerror("Input Error", "Please fill in all fields.")
            return
        
        # Gather inputs into a dictionary
        user_inputs = {
            "Subject": self.subject.get(),
            "Reader_Level": self.reader_level.get(),
            "Course_depth": self.course_depth.get(),
            "Content_Style": self.content_style.get(),
            "Language": self.language.get()
        }
        
        self.build_progress_screen()
        self.cancel_flag.clear()
        
        # Run course generation in a separate thread
        threading.Thread(target=self.run_course_generation, args=(user_inputs,), daemon=True).start()
    
    def run_course_generation(self, user_inputs):
        # Define a callback to update progress (this will be called from the async code)
        def progress_callback(processed, total):
            # Schedule an update to the GUI thread
            self.root.after(0, self.update_progress, processed, total)
        
        # Run the asynchronous course generation within an asyncio event loop
        asyncio.run(course_generation(user_inputs, progress_callback, self.cancel_flag))
        
        # Once done (or cancelled), schedule a message and reset the UI
        self.root.after(0, lambda: messagebox.showinfo("Done", "Course generation process finished."))
        self.root.after(0, self.build_input_form)

# --------------------------
# Run the Application
# --------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = CourseGeneratorApp(root)
    root.mainloop()
