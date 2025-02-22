import os
import datetime
import json
import logging
import asyncio
import aiofiles  # Asynchronous file operations
from openai import OpenAI

# Setup logging
logging.basicConfig(filename='error.log', level=logging.ERROR, 
                    format='%(asctime)s %(levelname)s: %(message)s')

# API key setup
OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
if not OPENAI_API_KEY:
    raise ValueError("The OpenAI API key must be provided.")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_user_inputs(placeholders):
    """Prompt the user for values for each placeholder (synchronously)."""
    user_inputs = {}
    for placeholder in placeholders:
        value = input(f"Enter value for {placeholder}: ")
        user_inputs[placeholder] = value
    print("User inputs collected successfully.")
    return user_inputs

def replace_placeholders(content, user_inputs):
    """Replace placeholders in the given content using user inputs (synchronously)."""
    for placeholder, value in user_inputs.items():
        content = content.replace(f'[{placeholder}]', str(value))
    return content

async def read_file_async(file_path):
    """Read and return the file's content asynchronously."""
    try:
        async with aiofiles.open(file_path, 'r', encoding='utf-8') as file:
            content = await file.read()
            return content
    except Exception as e:
        logging.error(f"Error reading file {file_path}: {e}")
        print(f"Error reading file {file_path}. Check error.log for details.")
        return None

async def save_file_async(content, output_path):
    """Save content to the given file path asynchronously."""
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
    """Call the OpenAI API asynchronously."""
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

def sanitize_filename(name):
    """Remove characters that are not allowed in filenames."""
    return "".join(c for c in name if c.isalnum() or c in (" ", "_", "-")).rstrip()

async def create_directory_async(directory_path):
    """Create directory asynchronously using asyncio.to_thread."""
    try:
        await asyncio.to_thread(os.makedirs, directory_path, exist_ok=True)
        return directory_path
    except Exception as e:
        logging.error(f"Error creating directory {directory_path}: {e}")
        print(f"Error creating directory {directory_path}. Check error.log for details.")
        return None

async def compute_automatic_placeholders(subject, reader_level, course_depth, content_style, language, course_folder, system_prompt_path, user_prompt_path):
    """
    Uses the OpenAI API to compute automated placeholder values based on manual inputs.
    Reader_Level and Course_depth are on a scale from 1 to 10.
    Returns a JSON object with keys:
    'Total_Reading_Time', 'Major_Lesson_Count', 'Major_Lesson_Word_Count',
    'Minimum_Micro_Lessons', 'Maximum_Micro_Lessons'
    Also saves the full reasoning prompt (system + user) in a .txt file.
    """
    # Read the system prompt from file.
    system_prompt = await read_file_async(system_prompt_path)
    if system_prompt is None:
        print("Failed to read the system prompt file.")
        return None, None

    # Read the user prompt template from file.
    user_prompt_template = await read_file_async(user_prompt_path)
    if user_prompt_template is None:
        print("Failed to read the user prompt file.")
        return None, None

    # Replace dynamic placeholders in the user prompt.
    user_prompt = replace_placeholders(user_prompt_template, {
         "Subject": subject,
         "Reader_Level": reader_level,
         "Course_depth": course_depth,
         "Content_Style": content_style,
         "Language": language
    })

    # Combine both prompts for record-keeping.
    auto_prompt_text = "System Prompt:\n" + system_prompt + "\n\nUser Prompt:\n" + user_prompt
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    auto_prompt_file = os.path.join(course_folder, f"AutoPlaceholderPrompt_{timestamp}.txt")
    await save_file_async(auto_prompt_text, auto_prompt_file)
    
    # Call the OpenAI API with the constructed prompts.
    response_text = await call_openai_api(system_prompt, user_prompt)
    
    try:
        computed_values = json.loads(response_text)
    except Exception as e:
        logging.error(f"Failed to parse computed placeholders JSON: {e}")
        computed_values = None
        
    return computed_values, auto_prompt_file

async def process_micro_lesson(major_folder, micro_lesson, user_inputs, content_prompt_file, question_prompt_file, timestamp):
    """Asynchronously process a single micro lesson with optimized async I/O."""
    micro_title = sanitize_filename(micro_lesson.get("microLessonTitle", "MicroLesson"))
    print(f"Processing Micro Lesson: {micro_title}")

    # Create folder for this micro lesson asynchronously.
    micro_folder = os.path.join(major_folder, micro_title)
    await create_directory_async(micro_folder)
    
    # Generate micro lesson content.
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
    
    # Generate assessment questions.
    question_prompt = await read_file_async(question_prompt_file)
    if question_prompt is None:
        print(f"Could not read question prompt file. Skipping question generation for {micro_title}.")
        return
        
    question_prompt_modified = replace_placeholders(question_prompt, user_inputs)
    
    # Read the generated micro lesson content.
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
    print(f"Saved questions for '{micro_title}'")

async def main():
    print("Starting course generation with optimized async I/O and automated placeholder computation...")
    
    # Define base paths for prompts and outputs.
    base_folder = r"C:\Users\erikf\Desktop\Appen\Base prompts"
    outline_prompt_file = os.path.join(base_folder, "Prompt Base – Outline-2.txt")
    content_prompt_file = os.path.join(base_folder, "Prompt Base – Content.txt")
    question_prompt_file = os.path.join(base_folder, "Prompt Base – Question.txt")
    course_outputs_root = r"C:\Users\erikf\Desktop\Appen\Course_outputs"
    
    # Define reasoning prompt files.
    reasoning_system_prompt_file = os.path.join(base_folder, "System prompt - Reason replacer.txt")
    reasoning_user_prompt_file = os.path.join(base_folder, "Prompt Base - Reason replacer.txt")

    # Step 1: Collect manual inputs only for key parameters.
    manual_placeholders = ["Subject", "Reader_Level", "Content_Style", "Course_depth", "Language"]
    user_inputs = get_user_inputs(manual_placeholders)
    
    # Step 2: Create a folder for the entire course based on the subject.
    course_folder_name = sanitize_filename(user_inputs.get("Subject", "Course"))
    course_folder = os.path.join(course_outputs_root, course_folder_name)
    await create_directory_async(course_folder)
    print(f"Course folder created: {course_folder}")
    
    # Step 3: Compute automated placeholders via the AI reasoning module.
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
        # Merge computed values with manual inputs.
        user_inputs.update(computed_placeholders)
        print("Combined placeholder values:")
        print(json.dumps(user_inputs, indent=2))
    else:
        print("Failed to compute automated placeholders.")
        return  # Stop the process if computation fails.
    
    # Save modified outline prompt.
    print("Reading and modifying outline prompt...")
    outline_prompt = await read_file_async(outline_prompt_file)
    if outline_prompt is None:
        print("Failed to read outline prompt file. Exiting.")
        return
        
    modified_outline_prompt = replace_placeholders(outline_prompt, user_inputs)
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    outline_prompt_saved = os.path.join(course_folder, f"OutlinePrompt_{timestamp}.txt")
    await save_file_async(modified_outline_prompt, outline_prompt_saved)

    # Outline generation system prompt.
    system_prompt_outline = (
        "You are a curriculum design specialist who creates personalized micro-learning courses. "
        "Generate a concise course outline in valid JSON format based on the provided prompt."
    )
    print("Generating course outline...")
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

    # Process each major lesson and its micro lessons.
    micro_tasks = []
    for major_lesson in course_outline.get("courseOutline", []):
        major_title = sanitize_filename(major_lesson.get("majorLessonTitle", "MajorLesson"))
        major_folder = os.path.join(course_folder, major_title)
        await create_directory_async(major_folder)
        print(f"Processing Major Lesson: {major_title}")

        micro_lessons = major_lesson.get("microLessons", [])
        for micro_lesson in micro_lessons:
            micro_tasks.append(
                process_micro_lesson(
                    major_folder, micro_lesson, user_inputs,
                    content_prompt_file, question_prompt_file, timestamp
                )
            )

    # Process all micro lessons concurrently.
    await asyncio.gather(*micro_tasks)
    print("Course generation with optimized async I/O and automated placeholder computation completed successfully.")

if __name__ == "__main__":
    asyncio.run(main())
