import json
import runpy
from pathlib import Path

import pytest

runner = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/resume_checkpoint.py'))


def sse(kind, response):
    return [f'event: {kind}\r\n'.encode(),
            ('data: ' + json.dumps({'type':kind,'response':response}) + '\r\n').encode(), b'\r\n']


def test_keepalives_do_not_end_slow_stream():
    ids=[]
    lines=sse('response.created',{'id':'synthetic'})
    lines.extend([b': keepalive\r\n',b'\r\n']*12)  # 180 seconds at documented cadence
    lines.extend(sse('response.completed',{'status':'completed','usage':{'input_tokens':9,'output_tokens':12}}))
    event, final=runner['response_stream'](lines,ids.append)
    assert ids==['synthetic'] and event=='response.completed' and final['usage']['output_tokens']==12


def test_disconnect_after_creation_does_not_look_complete():
    ids=[]
    with pytest.raises(EOFError):
        runner['response_stream'](sse('response.created',{'id':'synthetic'}),ids.append)
    assert ids==['synthetic']


@pytest.mark.parametrize('event',['response.incomplete','response.failed'])
def test_non_success_terminal_events_are_preserved(event):
    assert runner['response_stream'](sse(event,{'status':event.split('.')[-1]}),lambda _: None)[0]==event
