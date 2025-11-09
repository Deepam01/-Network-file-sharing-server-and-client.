import socket
import os
import ssl

# --- CONFIGURATION ---
SERVER_HOST = '127.0.0.1'
SERVER_PORT = 5001
BUFFER_SIZE = 4096
SEPARATOR = "<SEP>"
CLIENT_DIR = 'CLIENT_DOWNLOADS'

os.makedirs(CLIENT_DIR, exist_ok=True)

def connect_to_server():
    """Establishes a secure connection and handles initial handshake."""
    try:
        # Create a standard TCP socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        
        # Create SSL context for client
        # NOTE: check_hostname=False and verify_mode=ssl.CERT_NONE are used for self-signed certs
        # In a real app, you would use ssl.CERT_REQUIRED and load the CA cert.
        context = ssl.create_default_context(
            ssl.Purpose.SERVER_AUTH, 
            cafile=None
        )
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE 
        
        # Connect and wrap the socket
        ssl_sock = context.wrap_socket(sock, server_hostname=SERVER_HOST)
        ssl_sock.connect((SERVER_HOST, SERVER_PORT))
        
        print(f"[CONNECTED] to {SERVER_HOST}:{SERVER_PORT} securely.")
        return ssl_sock
    except Exception as e:
        print(f"[ERROR] Could not connect or secure connection: {e}")
        return None

def client_authentication(s):
    """Handles the authentication exchange with the server."""
    try:
        # Check for AUTH_REQUIRED signal
        auth_signal = s.recv(BUFFER_SIZE).decode().strip()
        if auth_signal != "AUTH_REQUIRED":
            print(f"[ERROR] Unexpected server response: {auth_signal}")
            return False

        while True:
            username = input("Username: ")
            password = input("Password: ")
            
            auth_command = f"USER {username} {password}"
            s.sendall(auth_command.encode())
            
            # Receive response
            response = s.recv(BUFFER_SIZE).decode().strip()
            if response == "AUTH_SUCCESS":
                print("[SUCCESS] Authentication successful.")
                return True
            elif response.startswith("AUTH_FAIL"):
                print(f"[FAIL] {response}. Try again.")
            else:
                print("[ERROR] Authentication failed due to an unexpected issue.")
                return False

    except Exception as e:
        print(f"[ERROR] Authentication failed: {e}")
        return False

def download_file(s, filename):
    """Handles downloading a file from the server."""
    try:
        print(f"[REQUEST] Sending DOWNLOAD command for '{filename}'...")
        # Send command
        s.sendall(f"DOWNLOAD{SEPARATOR}{filename}".encode())

        # Receive filesize
        filesize_response = s.recv(BUFFER_SIZE).decode()
        
        if filesize_response == "FILE_NOT_FOUND":
            print(f"[FAIL] File '{filename}' not found on server.")
            return

        filesize = int(filesize_response)
        
        # Send ACK and start receiving
        s.sendall(b'1')
        
        filepath = os.path.join(CLIENT_DIR, filename)
        received_bytes = 0
        
        print(f"[RECEIVING] {filename} ({filesize} bytes)...")
        with open(filepath, "wb") as f:
            while received_bytes < filesize:
                bytes_read = s.recv(BUFFER_SIZE)
                if not bytes_read:
                    break
                f.write(bytes_read)
                received_bytes += len(bytes_read)

        if received_bytes == filesize:
            print(f"[SUCCESS] Download of '{filename}' complete and saved to '{CLIENT_DIR}/'.")
        else:
            print(f"[FAIL] Incomplete download. Expected {filesize} bytes, got {received_bytes}.")

    except Exception as e:
        print(f"[ERROR] Download failed: {e}")

def upload_file(s, filename):
    """Handles uploading a file from the client to the server."""
    try:
        if not os.path.exists(filename):
            print(f"[FAIL] Local file '{filename}' not found.")
            return

        filesize = os.path.getsize(filename)
        
        # Send UPLOAD command, filename, and filesize
        upload_command = f"UPLOAD{SEPARATOR}{filename}{SEPARATOR}{filesize}"
        s.sendall(upload_command.encode())
        
        # Wait for server ACK
        ack = s.recv(BUFFER_SIZE).decode().strip()
        if ack != "ACK_READY":
            print(f"[FAIL] Server not ready for upload: {ack}")
            return

        print(f"[UPLOADING] {filename} ({filesize} bytes)...")
        
        # Send file data
        with open(filename, "rb") as f:
            while True:
                bytes_read = f.read(BUFFER_SIZE)
                if not bytes_read:
                    break
                s.sendall(bytes_read)
        
        # Wait for final status
        final_status = s.recv(BUFFER_SIZE).decode().strip()
        if final_status == "UPLOAD_SUCCESS":
            print(f"[SUCCESS] Upload of '{filename}' complete.")
        else:
            print(f"[FAIL] Upload failed: {final_status}")
            
    except Exception as e:
        print(f"[ERROR] Upload failed: {e}")

def list_files(s):
    """Requests and displays the file list from the server."""
    try:
        s.sendall("LIST".encode())
        print("[REQUEST] Sending LIST command...")
        
        # A simple method to receive all data until the server is done sending
        # In a robust app, you would send the size first or use a known delimiter.
        full_list = s.recv(BUFFER_SIZE).decode()
        
        print("\n--- Available Files on Server ---")
        if not full_list:
             print("No files found.")
        else:
            print(full_list)
        print("---------------------------------\n")

    except Exception as e:
        print(f"[ERROR] Listing files failed: {e}")

def main():
    s = connect_to_server()
    if s is None:
        return

    if not client_authentication(s):
        s.close()
        return

    while True:
        try:
            command_input = input("Enter command (LIST, DOWNLOAD <file>, UPLOAD <file>, EXIT): ").strip()
            
            if command_input.upper() == "EXIT":
                s.sendall("EXIT".encode())
                break
            
            elif command_input.upper() == "LIST":
                list_files(s)
            
            elif command_input.upper().startswith("DOWNLOAD"):
                try:
                    _, filename = command_input.split(maxsplit=1)
                    download_file(s, filename)
                except ValueError:
                    print("Usage: DOWNLOAD <filename>")
            
            elif command_input.upper().startswith("UPLOAD"):
                try:
                    _, filename = command_input.split(maxsplit=1)
                    upload_file(s, filename)
                except ValueError:
                    print("Usage: UPLOAD <filename>")

            else:
                print("Unknown command. Please use LIST, DOWNLOAD, UPLOAD, or EXIT.")
        
        except KeyboardInterrupt:
            print("\nExiting client...")
            break
        except Exception as e:
            print(f"[FATAL ERROR] {e}. Disconnecting.")
            break
    
    s.close()
    print("[DISCONNECTED] from server.")

if __name__ == '__main__':
    main()