import os
import datetime
import json
import logging
import concurrent.futures
from openai import OpenAI

# Setup logging to file
logging.basicConfig(filename='error.log', level=logging.ERROR, 
                    format='%(asctime)s %(levelname)s: %(message)s')

# Set your OpenAI API key here.
OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
if not OPENAI_API_KEY:
    raise ValueError("The OpenAI API key must be provided.")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_user_inputs(placeholders):
    """Prompt the user for values for each placeholder."""
    user_inputs = {}
    for placeholder in placeholders:
        value = input(f"Enter value for {placeholder}: ")
        user_inputs[placeholder] = value
    print("User inputs collected successfully.")
    return user_inputs

def replace_placeholders(content, user_inputs):
    """Replace placeholders in the given content using user inputs."""
    for placeholder, value in user_inputs.items():
        content = content.replace(f'[{placeholder}]', value)
    return content

def read_file(file_path):
    """Read and return the file's content."""
    with open(file_path, 'r', encoding='utf-8') as file:
        return file.read()

def save_file(content, output_path):
    """Save content to the given file path."""
    with open(output_path, 'w', encoding='utf-8') as file:
        file.write(content)
    print(f"File saved: {output_path}")
    return output_path

def call_openai_api(system_prompt, user_prompt):
    """Call the OpenAI API with a system prompt and user prompt.
       Uses 'gpt-4o-mini' for all calls. Logs error and returns None on failure."""
    try:
        print("Calling OpenAI API...")
        response = client.chat.completions.create(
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

def process_micro_lesson(major_folder, micro_lesson, user_inputs, content_prompt_file, question_prompt_file, timestamp):
    """Process a single micro lesson:
       - Generate and save micro lesson content.
       - Generate and save assessment questions based on the micro lesson content."""
    micro_title = sanitize_filename(micro_lesson.get("microLessonTitle", "MicroLesson"))
    print(f"Processing Micro Lesson: {micro_title}")
    
    # Create folder for this micro lesson
    micro_folder = os.path.join(major_folder, micro_title)
    os.makedirs(micro_folder, exist_ok=True)
    
    # Generate micro lesson content
    content_prompt = read_file(content_prompt_file)
    content_prompt_modified = replace_placeholders(content_prompt, user_inputs)
    # Replace the micro lesson title placeholder (use original value if available)
    micro_lesson_title = micro_lesson.get("microLessonTitle", micro_title)
    content_prompt_modified = content_prompt_modified.replace("[Micro Lesson Title]", micro_lesson_title)
    
    content_prompt_saved = os.path.join(micro_folder, f"ContentPrompt_{micro_title}_{timestamp}.txt")
    save_file(content_prompt_modified, content_prompt_saved)
    
    system_prompt_content = (
        "You are an expert curriculum designer. Generate detailed, engaging, and educational content "
        "for the micro lesson as per the instructions in the prompt. Return the content in valid JSON format."
    )
    micro_content_response = call_openai_api(system_prompt_content, content_prompt_modified)
    if micro_content_response is None:
        print(f"Error generating content for {micro_title}. Skipping this micro lesson.")
        return
    print(f"Micro Lesson '{micro_title}' Content Generated Successfully:")
    print(micro_content_response)
    
    micro_file_path = os.path.join(micro_folder, f"{micro_title}_{timestamp}.json")
    save_file(micro_content_response, micro_file_path)
    
    # Generate assessment questions
    question_prompt = read_file(question_prompt_file)
    question_prompt_modified = replace_placeholders(question_prompt, user_inputs)
    
    # Attach micro lesson content (read from saved file for consistency)
    try:
        micro_content = read_file(micro_file_path)
    except Exception as e:
        logging.error(f"Error reading micro lesson content for {micro_title}: {e}")
        print(f"Error reading micro lesson content for {micro_title}. Skipping question generation.")
        return
    
    question_prompt_modified += "\n\nMicro Lesson Content:\n" + micro_content
    question_prompt_saved = os.path.join(micro_folder, f"QuestionPrompt_{micro_title}_{timestamp}.txt")
    save_file(question_prompt_modified, question_prompt_saved)
    
    system_prompt_questions = (
        "You are an expert educator. Using the prompt provided, generate a set of multiple-choice questions "
        "based solely on the attached micro lesson content. Ensure there are exactly four options for each question, "
        "with one marked as correct. Return the questions in valid JSON format as specified."
    )
    questions_response = call_openai_api(system_prompt_questions, question_prompt_modified)
    if questions_response is None:
        print(f"Error generating questions for {micro_title}. Skipping question generation.")
        return
    
    print(f"Questions for Micro Lesson '{micro_title}' Generated Successfully:")
    print(questions_response)
    
    questions_file_path = os.path.join(micro_folder, f"Questions_{micro_title}_{timestamp}.json")
    save_file(questions_response, questions_file_path)
    print(f"Saved questions for '{micro_title}'")

def main():
    print("Starting course generation...")
    base_folder = r"C:\Users\erikf\Desktop\Appen\Base prompts"
    outline_prompt_file = os.path.join(base_folder, "Prompt Base – Outline-2.txt")
    content_prompt_file = os.path.join(base_folder, "Prompt Base – Content.txt")
    question_prompt_file = os.path.join(base_folder, "Prompt Base – Question.txt")
    course_outputs_root = r"C:\Users\erikf\Desktop\Appen\Course_outputs"

    # Get user inputs
    placeholders = [
        "Subject", "Total_Reading_Time", "Reader_Level", "Major_Lesson_Count",
        "Major_Lesson_Word_Count", "Minimum_Micro_Lessons", "Maximum_Micro_Lessons",
        "Content_Style", "Course_depth"
    ]
    user_inputs = get_user_inputs(placeholders)

    # Create a folder for the entire course based on the Subject
    course_folder_name = sanitize_filename(user_inputs.get("Subject", "Course"))
    course_folder = os.path.join(course_outputs_root, course_folder_name)
    os.makedirs(course_folder, exist_ok=True)
    print(f"Course folder created: {course_folder}")

    # Generate and save modified outline prompt
    print("Reading and modifying outline prompt...")
    outline_prompt = read_file(outline_prompt_file)
    modified_outline_prompt = replace_placeholders(outline_prompt, user_inputs)
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    outline_prompt_saved = os.path.join(course_folder, f"OutlinePrompt_{timestamp}.txt")
    save_file(modified_outline_prompt, outline_prompt_saved)

    # Outline generation system prompt
    system_prompt_outline = (
        "You are a curriculum design specialist who creates personalized micro-learning courses. "
        "Generate a concise course outline in valid JSON format based on the provided prompt."
    )
    print("Generating course outline...")
    outline_response = call_openai_api(system_prompt_outline, modified_outline_prompt)
    if outline_response is None:
        print("Failed to generate course outline.")
        return
    print("Course Outline Generated Successfully:")
    print(outline_response)

    try:
        course_outline = json.loads(outline_response)
    except Exception as e:
        logging.error(f"Failed to parse course outline JSON: {e}")
        print("Error parsing course outline JSON.")
        return

    # Process each major lesson sequentially; process each micro lesson in parallel
    for major_lesson in course_outline.get("courseOutline", []):
        major_title = sanitize_filename(major_lesson.get("majorLessonTitle", "MajorLesson"))
        major_folder = os.path.join(course_folder, major_title)
        os.makedirs(major_folder, exist_ok=True)
        print(f"Processing Major Lesson: {major_title}")

        micro_lessons = major_lesson.get("microLessons", [])
        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = []
            for micro_lesson in micro_lessons:
                futures.append(executor.submit(
                    process_micro_lesson, 
                    major_folder, 
                    micro_lesson, 
                    user_inputs, 
                    content_prompt_file, 
                    question_prompt_file, 
                    timestamp
                ))
            for future in concurrent.futures.as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logging.error(f"Error in processing micro lesson: {e}")
                    print(f"Error processing a micro lesson in {major_title}.")

    print("Course generation completed successfully.")

if __name__ == "__main__":
    main()
