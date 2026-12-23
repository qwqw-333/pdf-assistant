"""Single local session. Only the native host can supply filesystem paths."""
import json
import sys

# The Rust host always exchanges UTF-8, including on Windows pipes.
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
import backend

def send(obj):
    print(json.dumps(obj, ensure_ascii=True), flush=True)

def request(kind, **kwargs):
    send(dict(request=kind, **kwargs))
    reply = json.loads(input())
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply["value"]

def reorder(count, source, target, selected):
    return request("order", args=[count, source, target, sorted(selected)])

def main():
    backend.moved_order = reorder
    backend.page_subset = lambda count, selected, extract: request("subset", args=[count,selected,extract])
    service = backend.LocalBackend()
    service.dialog = lambda kind, multiple, name: request(kind, multiple=multiple, name=name)
    try:
        for line in sys.stdin:
            message = json.loads(line)
            send(service.invoke(message["action"], message["payload"]))
    finally:
        service.close()

if __name__ == "__main__":
    main()
