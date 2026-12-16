import gradio as gr
import os 
import json 
import requests
import uuid
from datetime import datetime, timezone

from tool_manager import ToolManager
from utils import (
    create_chat_wrapper,
    get_base_url,
    get_default_api_key,
    get_primary_model_name,
    get_secondary_model_name,
)
from api_call_extraction import get_api_call, parse_api_call
from api_call_extraction import parse_api_call
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

RUN_LOG_DIR = os.getenv("API_BANK_LOG_DIR", "run_logs")
RUN_EVENTS_PATH = os.path.join(RUN_LOG_DIR, "api_bank_events.jsonl")
RUN_SUMMARIES_PATH = os.path.join(RUN_LOG_DIR, "api_bank_runs.jsonl")

#Streaming endpoint 
API_URL = get_base_url() + "/chat/completions"

OPENAI_API_KEY = get_default_api_key()
PRIMARY_MODEL = get_primary_model_name()
SECONDARY_MODEL = get_secondary_model_name()

tool_manager = ToolManager()

proxies = None # {'http': 'http://', 'https': 'https://'} 


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def append_jsonl(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def normalize_chat_content(content):
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and "text" in item:
                    text_parts.append(str(item["text"]))
                elif "content" in item:
                    text_parts.append(str(item["content"]))
                else:
                    text_parts.append(json.dumps(item, ensure_ascii=False))
            else:
                text_parts.append(str(item))
        return "\n".join(part for part in text_parts if part)
    if isinstance(content, dict):
        if "text" in content:
            return str(content["text"])
        if "content" in content:
            return str(content["content"])
        return json.dumps(content, ensure_ascii=False)
    return str(content)

def history_to_chat(history):
    messages = []
    for item in history:
        if item['role'] in ('user', 'assistant'):
            messages.append({
                "role": item['role'],
                "content": normalize_chat_content(item['content']),
            })
    return messages

def history_to_backend(history):
    messages = []
    for item in history:
        if item['role'] == 'assistant':
            messages.append({
                "role": "assistant",
                "content": normalize_chat_content(item['content']),
            })
        elif item['role'] == 'system':
            messages.append({
                "role": "user",
                "content": normalize_chat_content(item['content']),
            })
    return messages

#Inferenec function
def predict(model_type, system_msg, inputs, top_p, temperature, chatbot=[], backend=[], history=[], backend_history=[], all_history=[]):  
    logging.info(f"model_type is {model_type}")
    gpt = create_chat_wrapper(model_type, api_key=OPENAI_API_KEY, proxies=proxies)

    logging.info(f"system message is ^^ {system_msg}")
    if system_msg.strip() == '':
        system_prompt = None
        payload = {
            "temperature" : temperature, #1.0,
            "top_p": top_p, #1.0,
            "n" : 1,
        }
    else:
        system_prompt = {"role": "system", "content": system_msg}
        payload = {
            "temperature" : 1.0,
            "top_p":1.0,
            "n" : 1,
        }
        
    run_id = str(uuid.uuid4())
    run_log = {
        "run_id": run_id,
        "started_at": utc_now_iso(),
        "model_type": model_type,
        "payload": payload,
        "user_input": inputs,
        "system_message": system_msg,
        "api_calls": [],
        "events": [],
    }

    def record_event(event_type, **fields):
        event = {
            "run_id": run_id,
            "timestamp": utc_now_iso(),
            "type": event_type,
            **fields,
        }
        run_log["events"].append(event)
        append_jsonl(RUN_EVENTS_PATH, event)

    record_event("run_started")

    if system_prompt:
        if all_history and all_history[0].get("role") == "system":
            all_history[0] = system_prompt
        else:
            all_history.insert(0, system_prompt)
    logging.info(f"Logging : user input is - {inputs}")
    record_event("user_input", content=inputs)
    all_history.append({"role": "user", "content": "(User) " + inputs})
    history.append({"role": "user", "content": "(User) " + inputs})
    messages = all_history.copy()
    backend = history_to_backend(backend_history)
    chat = history_to_chat(history)
    yield chat, backend, history, backend_history, all_history, ''  


    logging.info(f"Logging : payload is - {payload}")

    response = gpt.call(messages, **payload)
    model_output = normalize_chat_content(response['choices'][0]['message'].get('content'))
    while get_api_call(model_output):
        api_call_text = get_api_call(model_output)
        logging.info(f"Logging : api detected model_output is - {model_output}")  
        record_event(
            "api_call_detected",
            model_output=model_output,
            api_call=api_call_text,
        )
        backend_history.append({"role": "assistant", "content": "(API Call) " + api_call_text})
        all_history.append({"role": "assistant", "content": "(API Call) " + api_call_text})
        backend = history_to_backend(backend_history)
        chat = history_to_chat(history)
        yield chat, backend, history, backend_history, all_history, json.dumps(response, ensure_ascii=False)  
        
        api_name, param_dict = parse_api_call(model_output)
        result = None
        try:
            result = tool_manager.api_call(api_name, **param_dict)
        except Exception as e:
            api_result = '(API) ' + str(e)
        else:
            if result['exception']:
                api_result = '(API) Exception: ' + str(result['exception'])
            else:
                api_result = '(API) ' + str(result['output'])
        # print(api_result)
        api_call_log = {
            "api_call": api_call_text,
            "api_name": api_name,
            "parameters": param_dict,
            "raw_result": result,
            "display_result": api_result,
        }
        run_log["api_calls"].append(api_call_log)
        record_event("api_result", **api_call_log)
        logging.info(api_result)
        backend_history.append({"role": "system", "content": api_result})
        all_history.append({"role": "system", "content": api_result})
        backend = history_to_backend(backend_history)
        chat = history_to_chat(history)
        yield chat, backend, history, backend_history, all_history, json.dumps(response, ensure_ascii=False)  

        messages = all_history.copy()
        response = gpt.call(messages, **payload)
        model_output = normalize_chat_content(response['choices'][0]['message'].get('content'))

    logging.info(f"Logging : model_output is - {model_output}")  
    record_event("final_model_output", content=model_output)

    history.append({"role": "assistant", "content": model_output})
    all_history.append({"role": "assistant", "content": model_output})
    logging.info(f"Logging : history is - {history}")
    backend = history_to_backend(backend_history)
    chat = history_to_chat(history)

    logging.info(f"Logging : all_history is - {all_history}")
    run_log["completed_at"] = utc_now_iso()
    run_log["final_model_output"] = model_output
    run_log["history"] = history
    run_log["backend_history"] = backend_history
    run_log["all_history"] = all_history
    append_jsonl(RUN_SUMMARIES_PATH, run_log)
    record_event("run_completed", summary_path=RUN_SUMMARIES_PATH, events_path=RUN_EVENTS_PATH)
    yield chat, backend, history, backend_history, all_history, json.dumps(response, ensure_ascii=False)

#Resetting to blank
def reset_textbox():
    return gr.update(value='')

#to set a component as visible=False
def set_visible_false():
    return gr.update(visible=False)

#to set a component as visible=True
def set_visible_true():
    return gr.update(visible=True)

def update_api_key(api_key):
    global OPENAI_API_KEY
    OPENAI_API_KEY = api_key
    logging.info(f"Logging : OPENAI_API_KEY is - {OPENAI_API_KEY}")
    return 

title = """<h1 align="center">🔥GPT with API-Bank🎉</h1>"""

#display message for themes feature
intro = """<h3 align="center">🌟Chatting with ChatGPT while interacting with API-Bank implemented APIs🏆</h3>
"""

#Using info to add additional information about System message in GPT4
system_msg_info = "The prompt used for this conversation. You can modify it yourself to improve the behavior of AI Assistant."

prompt = '''
You will be given a API box, including a set of APIs, such as Calculator, Translator, WikiSearch, etc. When you want to use a API, you must search it by keywords in a API search engine. Try to describe it by these keywords. Then the tool search engine will return you the most related tool information (api name, description, input/output parameters). You should understand this information and use it in a natural way.
I am a client to help you communicate with the user (front stage), as well as help you communicate with the backend (I will play the backend too) for calling API (back stage, invisible to me). I will forward your response to the right receiver, it requires you to declare the recipient of your reply (Bot or API call) before each reply. 
During the dialogue with the user, you can always use the tool search engine (format: [ToolSearcher(keywords='keyword1 keyword2 ...')]) to search the tool you need. This searching process is invisible to the client. If the information is beyond your knowledge, call the API for queries if possible.
Note that if you encounter some required input parameters that you have not ever known its value, you have to collect it before calling API, instead of filling in the parameters directly by yourself.
For each new user request, call the needed APIs again for every requested factual result instead of reusing previous conversation results. If the user asks for both emergency or first-aid guidance and symptom matches, search for and call the emergency API and the symptom search API separately. If the user asks for a calculation, search for and call Calculator before giving the final total.
Here is an example for API search, ChatGPT represent you, and Client represent me.
Example:
Client: (User) Can you help me calculate something?
ChatGPT: (API call) [ToolSearcher(keywords='calculator')] (wait for the result)
Client: (API return) {"name": "Calculator", "description": "This API provides basic arithmetic operations: addition, subtraction, multiplication, and division.", "input_parameters": {"formula": {"type": "str", "description": "The formula that needs to be calculated. Only integers are supported. Valid operators are +, -, *, /, and (, ). For example, '(1 + 2) * 3'."}}, "output_parameters": {"result": {"type": "float", "description": "The result of the formula."}}}
ChatGPT: (Bot) Please provide the formula.
Client: (User) (5+3)*6
ChatGPT: (API call) [Calculator(formula='(5+3)*6')] (wait for the result)
Client: (API return) {'result': 48}
ChatGPT: (Bot) The result of (5+3)*6 is 48.
Client: (User) Thank you.

Now, we start. The following is the first utterence of Client:
'''.strip()

# Modifying existing Gradio Theme
theme = gr.themes.Soft(primary_hue="zinc", secondary_hue="green", neutral_hue="green",
                      text_size=gr.themes.sizes.text_lg)
custom_css = """#col_container { margin-left: auto; margin-right: auto;} #chatbot {height: 520px; overflow: auto;}"""

with gr.Blocks() as demo:

    gr.HTML(title)
    gr.HTML(intro)
    # gr.HTML('''<center><a href="https://huggingface.co/spaces/ysharma/ChatGPT4?duplicate=true"><img src="https://bit.ly/3gLdBN6" alt="Duplicate Space"></a>Duplicate the Space and run securely with your OpenAI API Key</center>''')

    with gr.Column(elem_id = "col_container"):
        api_key = gr.Textbox(
            label="LLM API Key",
            info="Optional for local Ollama. Default is taken from OLLAMA_API_KEY / OPENAI_API_KEY or falls back to 'ollama'.",
            value=OPENAI_API_KEY,
            visible=False,
        )
        model_type = gr.Radio(
            [PRIMARY_MODEL, SECONDARY_MODEL],
            label="Model",
            info="Select the local model served by your OpenAI-compatible endpoint.",
            value=PRIMARY_MODEL,
        )
        with gr.Accordion(label="System message:", open=False):
            system_msg = gr.Textbox(label="Instruct the AI Assistant to set its beaviour", info = system_msg_info, value=prompt)
            accordion_msg = gr.HTML(value="🚧 To set System message you will have to refresh the app", visible=False)
        with gr.Row():
            chatbot = gr.Chatbot(label='GPT', elem_id="chatbot")
            backend = gr.Chatbot(label='Backend', elem_id="backend")

        inputs = gr.Textbox(placeholder= "Hi there!", label= "Type an input and press Enter")
        state = gr.State([]) 
        backend_state = gr.State([])
        all_state = gr.State([])
        with gr.Row():
            with gr.Column(scale=7):
                b1 = gr.Button(value="Submit", variant="primary")
            with gr.Column(scale=3):
                server_status_code = gr.Textbox(label="LLM Server Response", )
    
        # top_p, temperature
        with gr.Accordion("Parameters", open=False):
            top_p = gr.Slider( minimum=-0, maximum=1.0, value=1.0, step=0.05, interactive=True, label="Top-p (nucleus sampling)",)
            temperature = gr.Slider( minimum=-0, maximum=5.0, value=1.0, step=0.1, interactive=True, label="Temperature",)

    #Event handling
    api_key.change(update_api_key, [api_key], [])

    inputs.submit( predict, [model_type, system_msg, inputs, top_p, temperature, chatbot, backend, state, backend_state, all_state], [chatbot, backend, state, backend_state, all_state, server_status_code],)  #openai_api_key
    b1.click( predict, [model_type, system_msg, inputs, top_p, temperature, chatbot, backend, state, backend_state, all_state], [chatbot, backend, state, backend_state, all_state, server_status_code],)  #openai_api_key
    
    inputs.submit(set_visible_false, [], [system_msg])
    b1.click(set_visible_false, [], [system_msg])
    inputs.submit(set_visible_true, [], [accordion_msg])
    b1.click(set_visible_true, [], [accordion_msg])
    
    b1.click(reset_textbox, [], [inputs])
    inputs.submit(reset_textbox, [], [inputs])
        
# demo.queue(max_size=99, concurrency_count=20).launch(debug=True)
if __name__ == "__main__":
    demo.queue(default_concurrency_limit=20)
    demo.launch(
        show_error=True,
        theme=theme,
        css=custom_css,
        server_port=int(os.getenv("GRADIO_SERVER_PORT", "7860")),
    )
