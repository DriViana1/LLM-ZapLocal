import os
import uuid
import asyncio
import pandas as pd

from dotenv import load_dotenv
from datetime import datetime, timedelta
from flask import Flask, request, session, current_app
from twilio.rest import Client
from twilio.twiml.messaging_response import MessagingResponse
from apscheduler.schedulers.background import BackgroundScheduler

from data.actions_database.files import upload_files 
from data.actions_database.admin_table import Conversations, Sessions
from ollama.ollama import generate_embeddings, generate_chat_response, get_all_models
from rag.utils import get_files, get_rag_context

from config import OLLAMA_BASE_URL, RAG_TOP_K, DEFAULT_RAG_TEMPLATE,SESSION_TIMEOUT, acessar_banco
load_dotenv()

ACC_SID = os.environ.get('TWILIO_ACCOUNT_SID')
AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN')
TWILIO_NUMBER = os.environ.get('TWILIO_SANDBOX_NUMBER')

app = Flask(__name__)
app.secret_key = "secret-key123"
app.config['SESSION_PERMANENT'] = timedelta(minutes=5)

# Upload Files / Train model
Upload = upload_files()

# Search new files
files = get_files()

####################################
## USUARIOS
####################################

sql = '''SELECT * from [NESA_GRT_DW].[Operacao].[VW_UsuariosChatbot]'''

#Substituir por consulta usando SQLAchemy
df = pd.read_sql(sql, acessar_banco())

####################################
## RESPOSTAS
####################################
def format_context(result):
    contexts = []
    citations = []
    
    try:
        if 'documents' in result:
            contexts.append(
                    "\n".join(
                        [text for text in result["documents"][0] if text is not None]
                    )
                )
        if 'metadatas' in result:
            citations.append(
                    {
                    "source": result["metadatas"][0],
                    "document": result["documents"][0],
                    "metadata": result["metadatas"][0],
                    }
                )
            
        return contexts, citations
    except Exception as e:
        print(e)


def format_body(query: str, context: str, template: str):
    id='42182419e950'
    model = get_all_models(id)
    print(model)

    context_string = "".join(context).strip()   

    if len(context) > 0:       
        template = template.replace("[context]", context_string)
        template = template.replace('[query]', query)

    body = dict()
    body["model"] = model
    body["messages"] = [{"role": "user", "content": template}]

    body["options"] = {"num_keep": 5,
                        "seed": 30,
                        "top_k": 10,
                        "top_p": 0.6,
                        "min_p": 0.0,
                        "tfs_z": 0.5,
                        "typical_p": 0.7,
                        "repeat_last_n": 20,
                        "temperature": 0,
                        "repeat_penalty": 0.9,
                        "presence_penalty": 1.0,
                        "frequency_penalty": 0.6,
                        "mirostat": 1,
                        "mirostat_tau": 0.8,
                        "mirostat_eta": 0.6,
                        "penalize_newline": True,
                        "num_predict": -1
                    }
    body["stream"] = False

    return body

def create_source(citations):
    content = set([doc['source'].split('\\')[-1] for doc in citations[0]['source']])

    if not content:
        return ""
    
    source_lit = list(content)
    source_lit.sort()
    sources_string = "Fontes:\n"

    for i, source in enumerate(source_lit):
        sources_string += f"{i+1}. {source}\n"

    return sources_string

def getanswer(texto):
    content = get_rag_context(texto, generate_embeddings, RAG_TOP_K)
    
    context, citations = format_context(content)

    source = create_source(citations)

    format_content = format_body(texto,context ,DEFAULT_RAG_TEMPLATE)

    ollama = asyncio.run(generate_chat_response(OLLAMA_BASE_URL, format_content))
    
    return ollama['message']['content'], source
   
    
def create_last_conversation(id_user, session_id, from_number, incoming_message, answer):
    form = {
        "id": id_user,
        "session_id":session_id,
        "sender":from_number,
        "message":incoming_message,
        "response":answer
        }

    Conversations.insert_new_conversation(form)

def session_store(session_id, id_user, from_number, email, message,start_time, end_time):   
    session_data = {
        "id":session_id,
        "user_id":id_user,
        "employee_number":from_number,
        "email": email,
        "last_message":message,
        "start_time":start_time,
        "end_time":end_time
        }
    
    Sessions.insert_new_session(session_data)
        
    return 'Session stored'


#################################################
## Interacao
#################################################
#client = Client(ACC_SID,AUTH_TOKEN)
user = []

def check_inactive_sessions():
    response = MessagingResponse()
    print(user)

    if user:
        numUser = user[0]
        UsuarioSessao = Sessions.get_session_number(numUser)
        print(UsuarioSessao.end_time)

        if len(UsuarioSessao.end_time) > 19:
            start_iteration = datetime.strptime(UsuarioSessao.end_time[:-7], '%Y-%m-%d %H:%M:%S')
        else:
            start_iteration = pd.to_datetime(UsuarioSessao.end_time, format='%Y-%m-%d %H:%M:%S')

        if datetime.now() - start_iteration > SESSION_TIMEOUT:
            print('Sem iteração a mais de 5 min')
            
            last_interaction = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            Sessions.update_session(numUser, last_interaction)
                
            response.message('Sessão expirada devido à inatividade, faça login novamente.')           
                
            return str(response)

scheduler = BackgroundScheduler()
scheduler.add_job(check_inactive_sessions, "interval", minutes=1)
scheduler.start()

@app.route('/wa')
def wa():
   
    return 'A interface está funcionando OK! ✅🤖'

@app.before_request
def update_session():
    session['last_iteraction'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    session['user_number'] = request.values.get('From', '').replace('Whatsapp:','')
    session.modified = True

@app.route('/whatsapp_webhook', methods=['POST'])
def whatsapp_webhook():
    from_number = request.values.get('From', '')
    incoming_message=request.values.get('Body', '').lower()
    number = from_number.split(':')
    number = number[1]
    bot_response = MessagingResponse()
    
    user.append(number)

    if 'users' not in session:
        session['users'] = {}
    if number not in session["users"]:
        session["users"][number] = {
            "step": "check_permission", 
            "matricula": "",
            "cpf": "",
            "start_iteration":""
            }
        
    user_data = session["users"][number] 

    try:
        if user_data['step'] == "check_permission":
            bot_response.message(
                "Olá, não consegui localizar seu número. Para continuar, informe sua matrícula de 4 dígitos se for funcionário (Ex.: 0123) ou 6 dígitos se for terceiro."
            )
            user_data['step'] = "ask_matricula"
            session.modified = True 
            return str(bot_response)

        if user_data['step'] == "ask_matricula":
            if incoming_message in df["employee_number"].values:
                
                search = df.loc[df["employee_number"] == incoming_message, "username_chatbot"].iloc[0]
                user.append(search)
                
                user_data['matricula'] = incoming_message
                user_data['start_iteration'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

                user_data["step"] = "ask_cpf"
                session.modified = True 
                bot_response.message("Encontrei seu usuário, agora informe o seu CPF (Ex.: 12345678901).")
                return str(bot_response)
            else:
                user_data["step"] =  "check_permission"
                session.modified = True 
        
        if user_data['step'] == "ask_cpf" and incoming_message in df["chave_acesso"].values:
            user_data["cpf"] = incoming_message
            user_data["step"] = "completed"
            session.modified = True
            bot_response.message("Obrigado! Seu cadastro foi validado. Como posso te ajudar?")
            return str(bot_response)
               
        if user_data['step'] == "completed":
            answer, source = getanswer(incoming_message)
            if answer in ['Como posso ajudar?']:
                bot_response.message().body(answer)
            else:
                bot_response.message().body(answer) 
                bot_response.message().body(source)

            return str(bot_response)            
        
    except Exception as e:
       print(f"Failed to send message: {e}")


if __name__=='__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)


