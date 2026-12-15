"""Explicit saved local conversation send, using the existing durable AI queue.

Trusted local UI only, not cross-app authorization. The reviewed payload is
recomputed and compared before send. A completed reply is never resent merely
because its local history write failed. No tools, file access or cloud fallback.
"""
import conversation_history as history
import ai_dialog
import local_ai


def send_reviewed(directory,key,revision,question,*,model,digest,prompt,
                  include_history=False,max_turns=4,confirmed=False,port=11434):
    if confirmed is not True:
        return {'status':'confirmation-required','text':None,'saved':False}
    if type(revision) is not int or type(prompt) is not str:
        raise ValueError('invalid reviewed context')
    proposal=history.preview(directory,key,question,include_history=include_history,max_turns=max_turns)
    if (proposal.get('status')!='review-required' or proposal['revision']!=revision
            or proposal['prompt']!=prompt):
        return {'status':'context-changed','text':None,'saved':False}
    request=dict(app='einstein',workspace='local-ui',model=model,digest=digest,prompt=prompt)
    if not local_ai._request_valid(request):
        return {'status':'rejected','text':None,'saved':False}
    reply=ai_dialog.submit(directory,model,digest,prompt,confirmed=True,port=port)
    if reply['status']!='completed':
        return reply|{'saved':False}
    # Preserve the received reply in the window even when retention fails.
    # Store original question, not the duplicated context payload.
    try:
        saved=history.append(directory,key,revision,question=question,answer=reply['text'],
                             model=model,digest=digest,confirmed=True)
    except Exception:
        saved={'status':'unconfirmed'}
    if saved['status']!='recorded':
        return {'status':'completed-history-unconfirmed','text':reply['text'],'saved':False,
                'history_status':saved['status'],'automatic_retry':False}
    return {'status':'completed','text':reply['text'],'saved':True,
            'revision':saved['revision'],'automatic_retry':False}
