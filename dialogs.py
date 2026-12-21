from uuid import uuid4

class Session:
    def __init__(self,id,title,history=None):
        self.id=id
        self.title=title
        if history is None:
            self.history=[]
        else:
            self.history=history

sessions=[]
def create_session(title):
    session_id=str(uuid4())
    session=Session(session_id,title)
    sessions.append(session)
    return session

def get_session(session_id):
    for session in sessions:
        if session.id==session_id:
            return session

def delete_session(session_id):
    session=get_session(session_id)
    if session is None:
        return False
    else:
        sessions.remove(session)
        return True



