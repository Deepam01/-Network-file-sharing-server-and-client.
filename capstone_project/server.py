import socket
import threading
import os
import ssl

# --- CONFIGURATION ---
SERVER_HOST = '127.0.0.1'  # Listen on localhost for this example
SERVER_PORT = 5001
BUFFER_SIZE = 4096
SEPARATOR = "<SEP>"
SERVER_DIR = 'SERVER_FILES'
CERTFILE = 'certs/server.crt'
KEYFILE = 'certs/server.key'
# Simple hardcoded user/pass for demonstration
USERS = {"admin": "password123"}

os.makedirs(SERVER_DIR, exist_ok=True) # Ensure shared directory exists

def authenticate(conn):
    """Handles client authentication."""
    try:
        conn.sendall("AUTH_REQUIRED".encode())
        
        # Receive credentials: "USER <username> <password>"
        auth_data = conn.recv(BUFFER_SIZE).decode().strip()
        if not auth_data.startswith("USER"):
            conn.sendall("AUTH_FAIL: Invalid format".encode())
            return None
            
        _, username, password = auth_data.split(maxsplit=2)
        
        if username in USERS and USERS[username] == password:
            conn.sendall("AUTH_SUCCESS".encode())
            print(f"[SUCCESS] Client '{username}' authenticated.")
            return username
        else:
            conn.sendall("AUTH_FAIL: Bad credentials".encode())
            print(f"[FAIL] Failed authentication attempt for '{username}'.")
            return None
    except Exception as e:
        print(f"Authentication error: {e}")
        return None

def handle_client(conn, addr):
    """Handles all client commands and file transfers."""
    print(f"[NEW CONNECTION] {addr} connected.")
    
    username = authenticate(conn)
    if not username:
        conn.close()
        return

    try:
        while True:
            # Receive command from client
            command_data = conn.recv(BUFFER_SIZE).decode()
            if not command_data:
                break

            parts = command_data.split(SEPARATOR)
            command = parts[0]
            
            if command == "LIST":
                print(f"[{username}] Requested LIST")
                # List files in the shared directory
                files = os.listdir(SERVER_DIR)
                file_list = "\n".join(files)
                conn.sendall(file_list.encode())

            elif command == "DOWNLOAD":
                # DOWNLOAD<SEP><filename>
                filename = parts[1]
                filepath = os.path.join(SERVER_DIR, filename)
                print(f"[{username}] Requested DOWNLOAD: {filename}")
                
                if os.path.exists(filepath):
                    filesize = os.path.getsize(filepath)
                    # Send size and confirmation
                    conn.sendall(f"{filesize}".encode())
                    conn.recv(1) # Wait for client's ACK

                    with open(filepath, "rb") as f:
                        while True:
                            bytes_read = f.read(BUFFER_SIZE)
                            if not bytes_read:
                                break
                            conn.sendall(bytes_read)
                    print(f"[{username}] File '{filename}' sent successfully.")
                else:
                    conn.sendall("FILE_NOT_FOUND".encode())

            elif command == "UPLOAD":
                # UPLOAD<SEP><filename><SEP><filesize> (Received via multiple sends in client)
                filename = parts[1]
                filesize = int(parts[2])
                filepath = os.path.join(SERVER_DIR, filename)
                print(f"[{username}] Incoming UPLOAD: {filename} ({filesize} bytes)")

                conn.sendall("ACK_READY".encode()) # Signal client to start sending

                # Receive file data
                received_bytes = 0
                with open(filepath, "wb") as f:
                    while received_bytes < filesize:
                        bytes_read = conn.recv(BUFFER_SIZE)
                        if not bytes_read:
                            break # Connection closed unexpectedly
                        f.write(bytes_read)
                        received_bytes += len(bytes_read)

                if received_bytes == filesize:
                    print(f"[{username}] File '{filename}' received successfully.")
                    conn.sendall("UPLOAD_SUCCESS".encode())
                else:
                    print(f"[{username}] Error receiving file '{filename}'. Expected {filesize}, got {received_bytes}.")
                    conn.sendall("UPLOAD_FAIL".encode())
                    # Clean up partial file if needed
                    os.remove(filepath) 

            elif command == "EXIT":
                print(f"[{username}] Disconnecting.")
                break

            else:
                conn.sendall("UNKNOWN_COMMAND".encode())

    except ssl.SSLError as e:
        print(f"[SSL Error] {addr}: {e}")
    except ConnectionResetError:
        print(f"[DISCONNECTED] {addr} (Connection Reset)")
    except Exception as e:
        print(f"[ERROR] Handler for {addr}: {e}")
    finally:
        conn.close()
        print(f"[CLOSED] Connection with {addr}")

def start_server():
    """Initializes and runs the secure, multithreaded server."""
    # 1. Create a basic TCP socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((SERVER_HOST, SERVER_PORT))
    sock.listen(5)
    
    # 2. Create SSL context and wrap the socket for encryption
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    # Load the server's certificate and private key
    context.load_cert_chain(certfile=CERTFILE, keyfile=KEYFILE)
    
    # Wrap the listening socket
    ssl_sock = context.wrap_socket(sock, server_side=True)

    print(f"[*] Listening securely on {SERVER_HOST}:{SERVER_PORT}")
    print(f"[*] Server files directory: {SERVER_DIR}")

    while True:
        try:
            # Wait for a connection
            conn, addr = ssl_sock.accept()
            # Start a new thread for the connected client
            client_thread = threading.Thread(target=handle_client, args=(conn, addr))
            client_thread.start()
            print(f"[ACTIVE CONNECTIONS] {threading.active_count() - 1}")
        except KeyboardInterrupt:
            print("\nShutting down server...")
            break
        except ssl.SSLError as e:
            print(f"SSL/TLS error during accept: {e}")
        except Exception as e:
            print(f"Server error: {e}")
            break

if __name__ == '__main__':
    start_server()