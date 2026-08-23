import socket

def start_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind(('127.0.0.1', 8001))
    server_socket.listen(1)
    print("Listening on 8001...")

    while True:
        client_socket, address = server_socket.accept()
        request = client_socket.recv(4096).decode('utf-8')
        print("====== REQUEST START ======")
        print(request)
        print("====== REQUEST END ======")
        response = "HTTP/1.1 200 OK\n\nOK"
        client_socket.send(response.encode('utf-8'))
        client_socket.close()

if __name__ == '__main__':
    start_server()
