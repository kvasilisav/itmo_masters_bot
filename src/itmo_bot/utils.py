import yaml
import json
import os

def load_config(config_path):
    with open(config_path, 'r') as file:
        return yaml.safe_load(file)

def get_program_data(program_name):
    try:
        with open(f"data/{program_name}.json", 'r', encoding='utf-8') as file:
            return json.load(file)
    except FileNotFoundError:
        return None

def load_all_programs_data():
    programs = {}
    for filename in os.listdir('data'):
        if filename.endswith('.json'):
            program_name = filename[:-5] # Remove .json
            programs[program_name] = get_program_data(program_name)
    return programs