"""项目自包含的 Dify DSL 构建函数，无 CopyFlow 或第三方运行时依赖。"""
def var(name,node,key):return {'variable':name,'value_selector':[node,key],'value_type':'string'}
def node(id_,type_,title,x,y,**data):
 return {'id':id_,'type':'custom','position':{'x':x,'y':y},'positionAbsolute':{'x':x,'y':y},'width':260,'height':100,'sourcePosition':'right','targetPosition':'left','selected':False,'data':{'type':type_,'title':title,'desc':'','selected':False,**data}}
def code(id_,title,x,y,text,inputs,outputs):
 return node(id_,'code',title,x,y,code_language='python3',code=text,variables=inputs,outputs={k:{'type':v,'children':None} for k,v in outputs.items()})
def build(api=False):
 return {'app':{'name':'员工服务台','description':'','icon':'🏢','icon_background':'#E4F1EB','mode':'advanced-chat','use_icon_as_answer_icon':False},'kind':'app','version':'0.6.0','dependencies':[],'workflow':{'conversation_variables':[],'environment_variables':[],'features':{'file_upload':{'enabled':False},'opening_statement':'','retriever_resource':{'enabled':True},'sensitive_word_avoidance':{'enabled':False},'speech_to_text':{'enabled':False},'suggested_questions':[],'suggested_questions_after_answer':{'enabled':False},'text_to_speech':{'enabled':False}},'graph':{}}}
