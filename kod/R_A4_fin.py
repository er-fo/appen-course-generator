import os
import datetime
import json
import logging
import asyncio
import aiofiles  # Asynchronous file operations
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

from openai import OpenAI

# --------------------------
# Global Constants and Setup
# --------------------------
logging.basicConfig(filename='error.log', level=logging.ERROR, 
                    format='%(asctime)s %(levelname)s: %(message)s')

OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
if not OPENAI_API_KEY:
    raise ValueError("The OpenAI API key must be provided.")

client = OpenAI(api_key=OPENAI_API_KEY)

# Base prompts and outputs directories
BASE_PROMPTS_FOLDER = r"C:\Users\erikf\Desktop\Appen\Base_prompts"
COURSE_OUTPUTS_ROOT = r"C:\Users\erikf\Desktop\Appen\Course_outputs"

# --------------------------
# UI Theme Constants
# --------------------------
COLORS = {
    'primary': '#2196F3',      # Modern blue
    'secondary': '#757575',    # Gray
    'background': '#F5F5F5',   # Light gray
    'text': '#212121',         # Dark gray
    'accent': '#FF4081'        # Pink accent
}

STYLES = {
    'heading': ('Helvetica', 20, 'bold'),
    'subheading': ('Helvetica', 16),
    'body': ('Helvetica', 12),
    'button': ('Helvetica', 11)
}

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
    outline_prompt_file = os.path.join(BASE_PROMPTS_FOLDER, "Prompt Base – Outline-2.txt")
    content_prompt_file = os.path.join(BASE_PROMPTS_FOLDER, "Prompt Base – Content.txt")
    question_prompt_file = os.path.join(BASE_PROMPTS_FOLDER, "Prompt Base – Question.txt")
    reasoning_system_prompt_file = os.path.join(BASE_PROMPTS_FOLDER, "System prompt - Reason replacer.txt")
    reasoning_user_prompt_file = os.path.join(BASE_PROMPTS_FOLDER, "Prompt Base - Reason replacer.txt")

    # Create course folder based on subject
    course_folder_name = sanitize_filename(user_inputs.get("Subject", "Course"))
    course_folder = os.path.join(COURSE_OUTPUTS_ROOT, course_folder_name)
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

    # Schedule processing of all micro lessons concurrently.
    micro_tasks = []
    for major_lesson in course_outline.get("courseOutline", []):
        if cancel_event.is_set():
            break
        major_title = sanitize_filename(major_lesson.get("majorLessonTitle", "MajorLesson"))
        major_folder = os.path.join(course_folder, major_title)
        await create_directory_async(major_folder)
        print(f"Processing Major Lesson: {major_title}\n")
        
        for micro_lesson in major_lesson.get("microLessons", []):
            if cancel_event.is_set():
                break
            task = asyncio.create_task(
                process_micro_lesson(major_folder, micro_lesson, user_inputs,
                                     content_prompt_file, question_prompt_file,
                                     timestamp, cancel_event)
            )
            micro_tasks.append(task)

    try:
        # Await tasks as they complete and update progress.
        for completed_task in asyncio.as_completed(micro_tasks):
            await completed_task
            processed_micro_lessons += 1
            progress_callback(processed_micro_lessons, total_micro_lessons)
    except Exception as e:
        logging.error(f"Error during concurrent processing: {e}")
        print(f"Error during course generation: {e}")
    finally:
        # Cancel any remaining tasks if we're stopping early
        if cancel_event.is_set():
            for task in micro_tasks:
                if not task.done():
                    task.cancel()
            print("\nCourse generation canceled by user.")
        else:
            print("\nCourse generation completed successfully.")

# --------------------------
# Assessment Quiz Window
# --------------------------
class AssessmentQuizWindow(tk.Toplevel):
    def __init__(self, parent, assessment_data):
        super().__init__(parent)
        self.title("Assessment Quiz")
        self.geometry("600x400")
        self.assessment_data = assessment_data
        self.questions = assessment_data.get("questions", [])
        self.current_question_index = 0
        self.score = 0
        self.selected_option = tk.StringVar()
        self.build_quiz_interface()
        self.show_question()
        
    def build_quiz_interface(self):
        self.question_label = tk.Label(self, text="", font=STYLES['subheading'], wraplength=500)
        self.question_label.pack(pady=20)
        
        self.options_frame = tk.Frame(self)
        self.options_frame.pack(pady=10)
        
        self.feedback_label = tk.Label(self, text="", font=STYLES['body'])
        self.feedback_label.pack(pady=10)
        
        self.submit_button = tk.Button(self, text="Submit Answer", font=STYLES['button'], command=self.submit_answer)
        self.submit_button.pack(pady=10)
        
    def show_question(self):
        if self.current_question_index < len(self.questions):
            question_data = self.questions[self.current_question_index]
            question_text = question_data.get("question", "No question text provided.")
            self.question_label.config(text=f"Q{self.current_question_index+1}: {question_text}")
            # Clear previous options
            for widget in self.options_frame.winfo_children():
                widget.destroy()
            self.selected_option.set("")
            options = question_data.get("options", [])
            for opt in options:
                rb = tk.Radiobutton(self.options_frame, text=opt, variable=self.selected_option, value=opt, font=STYLES['body'])
                rb.pack(anchor="w")
            self.feedback_label.config(text="")
        else:
            # Quiz finished, show final score
            self.question_label.config(text=f"Quiz completed! Your score: {self.score}/{len(self.questions)}")
            for widget in self.options_frame.winfo_children():
                widget.destroy()
            self.submit_button.config(text="Close", command=self.destroy)
            self.feedback_label.config(text="")
              
    def submit_answer(self):
        if self.current_question_index < len(self.questions):
            question_data = self.questions[self.current_question_index]
            correct_answer = question_data.get("correct", "")
            user_answer = self.selected_option.get()
            if not user_answer:
                messagebox.showwarning("No selection", "Please select an option before submitting.")
                return
            if user_answer == correct_answer:
                self.feedback_label.config(text="Correct!", fg="green")
                self.score += 1
            else:
                self.feedback_label.config(text=f"Incorrect! The correct answer was: {correct_answer}", fg="red")
            self.current_question_index += 1
            self.after(1500, self.show_question)

# --------------------------
# Tkinter GUI Application Frames
# --------------------------
class MainMenuFrame(tk.Frame):
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.controller = controller
        
        label = tk.Label(self, text="Welcome to the Course Generator", font=("Arial", 16))
        label.pack(pady=20)
        
        create_button = tk.Button(self, text="Create Course", width=20,
                                  command=lambda: controller.show_frame("CourseCreationFrame"))
        create_button.pack(pady=10)
        
        read_button = tk.Button(self, text="Read Courses", width=20,
                                command=lambda: controller.show_frame("CourseReaderFrame"))
        read_button.pack(pady=10)

class CourseCreationFrame(tk.Frame):
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.controller = controller
        self.cancel_flag = threading.Event()
        
        # Variables for user inputs
        self.subject = tk.StringVar()
        self.reader_level = tk.IntVar(value=5)
        self.course_depth = tk.IntVar(value=5)
        self.content_style = tk.StringVar()
        self.language = tk.StringVar()
        
        self.progress_bar = None
        self.progress_label = None
        
        self.build_input_form()
    
    def clear_frame(self):
        for widget in self.winfo_children():
            widget.destroy()
    
    def build_input_form(self):
        self.clear_frame()
        
        top_frame = tk.Frame(self)
        top_frame.pack(fill="x", pady=5)
        back_button = tk.Button(top_frame, text="Back to Menu",
                                command=lambda: self.controller.show_frame("MainMenuFrame"))
        back_button.pack(side="left", padx=5)
        
        form_frame = tk.Frame(self)
        form_frame.pack(pady=20)
        
        tk.Label(form_frame, text="Enter Course Subject:").grid(row=0, column=0, sticky="w")
        tk.Entry(form_frame, textvariable=self.subject, width=40).grid(row=0, column=1, pady=5)
        
        tk.Label(form_frame, text="Reader Level (1-10):").grid(row=1, column=0, sticky="w")
        tk.Scale(form_frame, from_=1, to=10, orient="horizontal", variable=self.reader_level).grid(row=1, column=1, pady=5)
        
        tk.Label(form_frame, text="Course Depth (1-10):").grid(row=2, column=0, sticky="w")
        tk.Scale(form_frame, from_=1, to=10, orient="horizontal", variable=self.course_depth).grid(row=2, column=1, pady=5)
        
        tk.Label(form_frame, text="Content Style:").grid(row=3, column=0, sticky="w")
        tk.Entry(form_frame, textvariable=self.content_style, width=40).grid(row=3, column=1, pady=5)
        
        tk.Label(form_frame, text="Language:").grid(row=4, column=0, sticky="w")
        tk.Entry(form_frame, textvariable=self.language, width=40).grid(row=4, column=1, pady=5)
        
        button_frame = tk.Frame(self)
        button_frame.pack(pady=20)
        generate_button = tk.Button(button_frame, text="Generate Course", command=self.start_generation)
        generate_button.pack()
    
    def build_progress_screen(self):
        self.clear_frame()
        
        top_frame = tk.Frame(self)
        top_frame.pack(fill="x", pady=5)
        back_button = tk.Button(top_frame, text="Back to Menu",
                                command=self.cancel_and_go_back)
        back_button.pack(side="left", padx=5)
        
        self.progress_label = tk.Label(self, text="Course Generation Progress:")
        self.progress_label.pack(pady=10)
        
        self.progress_bar = ttk.Progressbar(self, orient="horizontal", length=400, mode="determinate")
        self.progress_bar.pack(pady=10)
        self.progress_bar["maximum"] = 100
        
        self.cancel_button = tk.Button(self, text="Cancel Generation", command=self.cancel_generation)
        self.cancel_button.pack(pady=10)
    
    def update_progress(self, processed, total):
        percent = (processed / total) * 100 if total else 100
        self.progress_bar["value"] = percent
        self.progress_label.config(text=f"Processed {processed} out of {total} micro lessons ({percent:.1f}%)")
    
    def cancel_generation(self):
        self.cancel_flag.set()
        messagebox.showwarning("Cancelled", "Course generation has been cancelled!")
    
    def cancel_and_go_back(self):
        self.cancel_generation()
        self.build_input_form()
        self.controller.show_frame("MainMenuFrame")
    
    def start_generation(self):
        # Validate inputs
        if not self.subject.get() or not self.content_style.get() or not self.language.get():
            messagebox.showerror("Input Error", "Please fill in all fields.")
            return
        
        user_inputs = {
            "Subject": self.subject.get(),
            "Reader_Level": self.reader_level.get(),
            "Course_depth": self.course_depth.get(),
            "Content_Style": self.content_style.get(),
            "Language": self.language.get()
        }
        
        self.build_progress_screen()
        self.cancel_flag.clear()
        
        threading.Thread(target=self.run_course_generation, args=(user_inputs,), daemon=True).start()
    
    def run_course_generation(self, user_inputs):
        def progress_callback(processed, total):
            self.after(0, self.update_progress, processed, total)
        
        asyncio.run(course_generation(user_inputs, progress_callback, self.cancel_flag))
        
        self.after(0, lambda: messagebox.showinfo("Done", "Course generation process finished."))
        self.after(0, self.build_input_form)

class CourseReaderFrame(tk.Frame):
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.controller = controller
        self.configure(bg=COLORS['background'])
        
        # Top control frame with Back and Refresh buttons
        top_frame = tk.Frame(self, bg=COLORS['background'])
        top_frame.pack(fill="x", pady=10)
        
        back_button = tk.Button(top_frame, 
                              text="← Back",
                              font=STYLES['button'],
                              bg=COLORS['background'],
                              fg=COLORS['primary'],
                              relief='flat',
                              cursor='hand2',
                              command=lambda: controller.show_frame("MainMenuFrame"))
        back_button.pack(side="left", padx=10)
        
        refresh_button = tk.Button(top_frame, 
                                 text="⟳ Refresh Courses",
                                 font=STYLES['button'],
                                 bg=COLORS['primary'],
                                 fg='white',
                                 relief='flat',
                                 cursor='hand2',
                                 command=self.load_tree)
        refresh_button.pack(side="right", padx=10)
        refresh_button.bind('<Enter>', lambda e: refresh_button.configure(bg='#1976D2'))
        refresh_button.bind('<Leave>', lambda e: refresh_button.configure(bg=COLORS['primary']))
        
        # Mode toggle frame
        self.mode = "read"  # default mode
        mode_frame = tk.Frame(self, bg=COLORS['background'])
        mode_frame.pack(fill="x", pady=5)
        read_mode_button = tk.Button(mode_frame, text="Read Mode", font=STYLES['button'],
                                     bg=COLORS['primary'], fg='white',
                                     command=lambda: self.set_mode("read"))
        read_mode_button.pack(side="left", padx=10)
        assessment_mode_button = tk.Button(mode_frame, text="Assessment Mode", font=STYLES['button'],
                                     bg=COLORS['primary'], fg='white',
                                     command=lambda: self.set_mode("assessment"))
        assessment_mode_button.pack(side="left", padx=10)
        
        # Title for the file browser
        title_label = tk.Label(self, 
                             text="Course Explorer",
                             font=STYLES['subheading'],
                             bg=COLORS['background'],
                             fg=COLORS['text'])
        title_label.pack(pady=(0, 10))
        
        # Create a frame for the treeview and scrollbar
        tree_frame = tk.Frame(self, bg=COLORS['background'])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Style the Treeview
        style = ttk.Style()
        style.configure("Treeview", 
                       background=COLORS['background'],
                       foreground=COLORS['text'],
                       rowheight=25,
                       fieldbackground=COLORS['background'],
                       font=STYLES['body'])
        
        style.configure("Treeview.Heading", 
                       font=STYLES['body'],
                       background=COLORS['primary'],
                       foreground="white")
        
        style.map('Treeview', 
                 background=[('selected', COLORS['primary'])],
                 foreground=[('selected', 'white')])
        
        # Create a Treeview widget to display the file structure
        self.tree = ttk.Treeview(tree_frame)
        self.tree.pack(side='left', fill="both", expand=True)
        
        # Add a vertical scrollbar to the tree
        style.configure("Custom.Vertical.TScrollbar", 
                       background=COLORS['secondary'],
                       troughcolor=COLORS['background'])
        
        vsb = ttk.Scrollbar(tree_frame, 
                          orient="vertical", 
                          command=self.tree.yview, 
                          style="Custom.Vertical.TScrollbar")
        vsb.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=vsb.set)
        
        # Bind events: when a folder is opened, populate its children; double-click to open files or assessments
        self.tree.bind("<<TreeviewOpen>>", self.on_tree_open)
        self.tree.bind("<Double-1>", self.on_tree_double_click)
        
        # Status bar at bottom
        self.status_var = tk.StringVar(value="Ready")
        status_bar = tk.Label(self, 
                            textvariable=self.status_var,
                            font=('Helvetica', 10),
                            bg=COLORS['background'],
                            fg=COLORS['secondary'],
                            anchor='w')
        status_bar.pack(side='bottom', fill='x', padx=10, pady=5)
        
        # Load the root of the tree from the course outputs directory
        self.load_tree()
    
    def set_mode(self, mode):
        self.mode = mode
        self.load_tree()
    
    def load_tree(self):
        # Clear any existing nodes
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # Check if the COURSE_OUTPUTS_ROOT exists and populate
        if os.path.exists(COURSE_OUTPUTS_ROOT):
            self.status_var.set("Loading courses...")
            course_count = 0
            
            for course in os.listdir(COURSE_OUTPUTS_ROOT):
                course_path = os.path.join(COURSE_OUTPUTS_ROOT, course)
                if os.path.isdir(course_path):
                    # Each course becomes a root node
                    node = self.tree.insert("", "end", text=course, values=[course_path])
                    # Insert a dummy child to make the folder expandable
                    self.tree.insert(node, "end", text="dummy")
                    course_count += 1
            
            self.status_var.set(f"Found {course_count} courses")
        else:
            self.status_var.set("No course outputs directory found")
            messagebox.showinfo("Info", "No course outputs directory found.")
    
    def populate_tree(self, parent, path):
        try:
            items = sorted(os.listdir(path), key=lambda x: (not os.path.isdir(os.path.join(path, x)), x.lower()))
            for item in items:
                abs_path = os.path.join(path, item)
                if os.path.isdir(abs_path):
                    node = self.tree.insert(parent, "end", text=item, values=[abs_path], tags=('folder',))
                    self.tree.insert(node, "end", text="dummy")
                else:
                    # In assessment mode, only show files that start with "Questions_"
                    # In read mode, filter out the assessment files.
                    if self.mode == "assessment":
                        if not item.startswith("Questions_"):
                            continue
                    else:
                        if item.startswith("Questions_"):
                            continue
                    self.tree.insert(parent, "end", text=item, values=[abs_path], tags=('file',))
            
            self.status_var.set(f"Loaded items from {os.path.basename(path)}")
        except Exception as e:
            self.status_var.set(f"Error: {str(e)}")
            print(f"Error populating tree for {path}: {e}")
    
    def on_tree_open(self, event):
        node = self.tree.focus()
        abs_path = self.tree.item(node, "values")[0]
        children = self.tree.get_children(node)
        if children:
            first_child = children[0]
            if self.tree.item(first_child, "text") == "dummy":
                self.tree.delete(first_child)
                self.populate_tree(node, abs_path)
    
    def on_tree_double_click(self, event):
        selected = self.tree.selection()
        if selected:
            item = selected[0]
            abs_path = self.tree.item(item, "values")[0]
            if os.path.isfile(abs_path):
                if self.mode == "assessment":
                    # In assessment mode, open the assessment quiz window
                    try:
                        with open(abs_path, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        AssessmentQuizWindow(self, data)
                    except Exception as e:
                        self.status_var.set(f"Error: {str(e)}")
                        messagebox.showerror("Error", f"Could not open assessment file: {e}")
                else:
                    # In read mode, open the file content in a popup
                    try:
                        with open(abs_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        self.show_file_popup(os.path.basename(abs_path), content)
                    except Exception as e:
                        self.status_var.set(f"Error: {str(e)}")
                        messagebox.showerror("Error", f"Could not open file: {e}")
    
    def show_file_popup(self, title, content):
        popup = tk.Toplevel(self)
        popup.title(title)
        popup.geometry("800x600")
        popup.configure(bg=COLORS['background'])
        
        popup.update_idletasks()
        width = popup.winfo_width()
        height = popup.winfo_height()
        x = (popup.winfo_screenwidth() // 2) - (width // 2)
        y = (popup.winfo_screenheight() // 2) - (height // 2)
        popup.geometry(f'{width}x{height}+{x}+{y}')
        
        header = tk.Frame(popup, bg=COLORS['primary'], height=40)
        header.pack(fill='x')
        
        title_label = tk.Label(header, 
                              text=title,
                              font=STYLES['subheading'],
                              bg=COLORS['primary'],
                              fg='white')
        title_label.pack(side='left', padx=15, pady=5)
        
        content_frame = tk.Frame(popup, bg=COLORS['background'])
        content_frame.pack(fill='both', expand=True, padx=15, pady=15)
        
        text_area = scrolledtext.ScrolledText(
            content_frame, 
            wrap=tk.WORD, 
            font=('Consolas', 11),
            bg='white',
            fg=COLORS['text'],
            insertbackground=COLORS['text'],
            selectbackground=COLORS['primary'],
            selectforeground='white',
            bd=0,
            padx=10,
            pady=10
        )
        text_area.pack(expand=True, fill="both")
        text_area.insert(tk.END, content)
        text_area.configure(state="disabled")
        
        footer = tk.Frame(popup, bg=COLORS['background'], height=50)
        footer.pack(fill='x')
        
        close_button = tk.Button(
            footer, 
            text="Close",
            font=STYLES['button'],
            bg=COLORS['secondary'],
            fg='white',
            relief='flat',
            cursor='hand2',
            width=10,
            command=popup.destroy
        )
        close_button.pack(pady=10)
        close_button.bind('<Enter>', lambda e: close_button.configure(bg='#616161'))
        close_button.bind('<Leave>', lambda e: close_button.configure(bg=COLORS['secondary']))

# --------------------------
# Main Application Controller
# --------------------------
class CourseApp(tk.Tk):
    def __init__(self, *args, **kwargs):
        tk.Tk.__init__(self, *args, **kwargs)
        self.title("Course Generator")
        self.geometry("800x600")  # Larger default size
        
        self.configure(bg=COLORS['background'])
        
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width - 800) // 2
        y = (screen_height - 600) // 2
        self.geometry(f'800x600+{x}+{y}')
        
        container = tk.Frame(self, bg=COLORS['background'])
        container.pack(side="top", fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        
        self.frames = {}
        for F in (MainMenuFrame, CourseCreationFrame, CourseReaderFrame):
            frame = F(container, self)
            self.frames[F.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")
        
        self.show_frame("MainMenuFrame")
    
    def show_frame(self, frame_name):
        frame = self.frames[frame_name]
        frame.tkraise()

# --------------------------
# Run the Application
# --------------------------
if __name__ == "__main__":
    app = CourseApp()
    app.mainloop()
