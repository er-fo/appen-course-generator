import os
import datetime
from openai import OpenAI

# Ask for the OpenAI API key in the terminal
OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"

if not OPENAI_API_KEY:
    raise ValueError("The OpenAI API key must be provided.")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_user_inputs(placeholders):
    """Ask the user for input based on placeholder names."""
    user_inputs = {}
    for placeholder in placeholders:
        value = input(f"Enter value for {placeholder}: ")
        user_inputs[placeholder] = value
    return user_inputs

def replace_placeholders(file_path, user_inputs):
    """Replace placeholders in a file with user inputs."""
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        for placeholder, value in user_inputs.items():
            content = content.replace(f'[{placeholder}]', value)
        
        return content
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return None

def save_modified_file(original_filename, content, output_folder):
    """Save the modified file with a timestamp."""
    try:
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        new_filename = f"{os.path.splitext(original_filename)[0]}_{timestamp}.txt"
        output_path = os.path.join(output_folder, new_filename)
        
        with open(output_path, 'w', encoding='utf-8') as file:
            file.write(content)
        
        return output_path
    except Exception as e:
        print(f"Error saving modified file: {e}")
        return None

def call_openai_api(system_prompt, user_prompt):
    """Call OpenAI API with a system prompt and user input."""
    try:
        response = client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"OpenAI API error: {e}")
        return None

def main():
    base_folder = "C:\\Users\\erikf\\Desktop\\Appen\\Base prompts"
    output_folder = "C:\\Users\\erikf\\Desktop\\Appen\\Output prompts"
    
    placeholders = [
        "Subject", "Total_Reading_Time", "Reader_Level", "Major_Lesson_Count", 
        "Major_Lesson_Word_Count", "Minimum_Micro_Lessons", "Maximum_Micro_Lessons", 
        "Content_Style", "Course_depth"
    ]
    
    system_prompt = """You are a curriculum design specialist who creates personalized micro-learning courses. Your task is to generate a concise course outline in JSON format based on specific parameters.
For this outline generation:
1. Create exactly [Major_Lesson_Count] major lessons
2. Ensure content matches the [Reader_Level] (1-10 scale)
3. Adapt complexity based on [Course_depth] (1-10 scale)
4. Use the appropriate [Content_Style]
5. Structure each major lesson with [Minimum_Micro_Lessons] to [Maximum_Micro_Lessons]

Maintain a logical progression of topics that builds knowledge systematically. Return only the valid JSON object without commentary, explanations, or formatting outside the JSON structure."""  # Replace with actual system prompt
    file_path = os.path.join(base_folder, "Prompt Base – Outline-2.txt")
    
    user_inputs = get_user_inputs(placeholders)
    modified_content = replace_placeholders(file_path, user_inputs)
    
    if modified_content:
        output_path = save_modified_file("Prompt Base – Outline-2.txt", modified_content, output_folder)
        if output_path:
            response = call_openai_api(system_prompt, modified_content)
            if response:
                print(f"API Response:\n{response}\n")
            else:
                print("Failed to get a response from OpenAI")

if __name__ == "__main__":
    main()
