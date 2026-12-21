#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN

#include <winsock2.h>
#include <windows.h>
#include <ws2tcpip.h>

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#pragma comment(lib, "ws2_32.lib")

#define REQUEST_MAGIC 0x42554D45u
#define RESPONSE_MAGIC 0x52554D45u
#define PROTOCOL_VERSION 1u
#define HANDLE_VALUE 1u

#define OP_IS_CONNECTED 1u
#define OP_OPEN 2u
#define OP_CLOSE 3u
#define OP_WRITE 4u
#define OP_CHECK_IN_QUE 5u
#define OP_READ 6u
#define OP_FLUSH 7u

#define MAX_RESPONSE_BYTES (1024u * 1024u)

typedef struct
{
    uint32_t magic;
    uint16_t version;
    uint16_t opcode;
    uint32_t payload_len;
} BridgeRequestHeader;

typedef struct
{
    uint32_t magic;
    uint16_t version;
    uint16_t opcode;
    int32_t status;
    uint32_t payload_len;
} BridgeResponseHeader;

static CRITICAL_SECTION g_lock;
static int g_lock_ready = 0;
static SOCKET g_socket = INVALID_SOCKET;
static int g_winsock_ready = 0;
static unsigned long g_read_timeout_ms = 1000;
static unsigned long g_write_timeout_ms = 1000;
static unsigned long g_baudrate = 0;
static char g_log_path[MAX_PATH];

static void close_bridge_socket_unlocked(void)
{
    if (g_socket != INVALID_SOCKET)
    {
        closesocket(g_socket);
        g_socket = INVALID_SOCKET;
    }
}

static void bytes_to_hex_preview(const uint8_t *data, size_t len, char *buffer, size_t buffer_len)
{
    size_t preview_len;
    size_t index;

    if (buffer_len == 0)
    {
        return;
    }
    buffer[0] = '\0';
    if (data == NULL || len == 0)
    {
        return;
    }

    preview_len = len;
    if (preview_len > 64)
    {
        preview_len = 64;
    }

    for (index = 0; index < preview_len && (index * 2u + 3u) < buffer_len; ++index)
    {
        (void)snprintf(buffer + index * 2u, buffer_len - index * 2u, "%02x", data[index]);
    }
    if (preview_len < len)
    {
        (void)snprintf(buffer + preview_len * 2u, buffer_len - preview_len * 2u, "...");
    }
}

static void write_log_line(const char *fmt, ...)
{
    FILE *stream;
    SYSTEMTIME now;
    va_list args;

    if (g_log_path[0] == '\0')
    {
        return;
    }

    stream = fopen(g_log_path, "a");
    if (stream == NULL)
    {
        return;
    }

    GetLocalTime(&now);
    (void)fprintf(
        stream,
        "%04u-%02u-%02u %02u:%02u:%02u.%03u ",
        (unsigned)now.wYear,
        (unsigned)now.wMonth,
        (unsigned)now.wDay,
        (unsigned)now.wHour,
        (unsigned)now.wMinute,
        (unsigned)now.wSecond,
        (unsigned)now.wMilliseconds);

    va_start(args, fmt);
    (void)vfprintf(stream, fmt, args);
    va_end(args);
    (void)fputc('\n', stream);
    (void)fclose(stream);
}

static void init_log_path(HMODULE module_handle)
{
    DWORD copied;
    char *last_backslash;

    g_log_path[0] = '\0';
    copied = GetModuleFileNameA(module_handle, g_log_path, (DWORD)sizeof(g_log_path));
    if (copied == 0 || copied >= sizeof(g_log_path))
    {
        g_log_path[0] = '\0';
        return;
    }
    last_backslash = strrchr(g_log_path, '\\');
    if (last_backslash == NULL)
    {
        g_log_path[0] = '\0';
        return;
    }
    *(last_backslash + 1) = '\0';
    (void)strncat(g_log_path, "EmgUsbShim.log", sizeof(g_log_path) - strlen(g_log_path) - 1u);
}

static int ensure_winsock_unlocked(void)
{
    WSADATA wsadata;
    int result;

    if (g_winsock_ready)
    {
        return 1;
    }

    result = WSAStartup(MAKEWORD(2, 2), &wsadata);
    if (result != 0)
    {
        write_log_line("WSAStartup failed result=%d", result);
        return 0;
    }

    g_winsock_ready = 1;
    return 1;
}

static int send_all_unlocked(const uint8_t *buffer, uint32_t length)
{
    uint32_t sent_total = 0;

    while (sent_total < length)
    {
        int sent_now = send(g_socket, (const char *)(buffer + sent_total), (int)(length - sent_total), 0);
        if (sent_now <= 0)
        {
            return 0;
        }
        sent_total += (uint32_t)sent_now;
    }
    return 1;
}

static int recv_all_unlocked(uint8_t *buffer, uint32_t length)
{
    uint32_t received_total = 0;

    while (received_total < length)
    {
        int received_now = recv(g_socket, (char *)(buffer + received_total), (int)(length - received_total), 0);
        if (received_now <= 0)
        {
            return 0;
        }
        received_total += (uint32_t)received_now;
    }
    return 1;
}

static int connect_bridge_unlocked(void)
{
    char host[64];
    char port_text[16];
    struct sockaddr_in address;
    SOCKET candidate;
    const char *env_host;
    const char *env_port;
    unsigned short port = 28031;
    int flag = 1;

    if (g_socket != INVALID_SOCKET)
    {
        return 1;
    }
    if (!ensure_winsock_unlocked())
    {
        return 0;
    }

    (void)memset(host, 0, sizeof(host));
    (void)strncpy(host, "127.0.0.1", sizeof(host) - 1u);
    env_host = getenv("EMU_EMGUSB_BRIDGE_HOST");
    if (env_host != NULL && env_host[0] != '\0')
    {
        (void)strncpy(host, env_host, sizeof(host) - 1u);
        host[sizeof(host) - 1u] = '\0';
    }

    env_port = getenv("EMU_EMGUSB_BRIDGE_PORT");
    if (env_port != NULL && env_port[0] != '\0')
    {
        unsigned long parsed = strtoul(env_port, NULL, 10);
        if (parsed > 0 && parsed <= 65535u)
        {
            port = (unsigned short)parsed;
        }
    }
    (void)snprintf(port_text, sizeof(port_text), "%u", (unsigned)port);

    candidate = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (candidate == INVALID_SOCKET)
    {
        write_log_line("socket failed wsa=%d", WSAGetLastError());
        return 0;
    }
    (void)setsockopt(candidate, IPPROTO_TCP, TCP_NODELAY, (const char *)&flag, sizeof(flag));

    (void)memset(&address, 0, sizeof(address));
    address.sin_family = AF_INET;
    address.sin_port = htons(port);
    if (InetPtonA(AF_INET, host, &address.sin_addr) != 1)
    {
        write_log_line("InetPton failed host=%s port=%s", host, port_text);
        closesocket(candidate);
        return 0;
    }

    if (connect(candidate, (const struct sockaddr *)&address, sizeof(address)) == SOCKET_ERROR)
    {
        write_log_line("connect failed host=%s port=%s wsa=%d", host, port_text, WSAGetLastError());
        closesocket(candidate);
        return 0;
    }

    g_socket = candidate;
    write_log_line("bridge connected host=%s port=%s", host, port_text);
    return 1;
}

static int bridge_request_unlocked(
    uint16_t opcode,
    const void *payload,
    uint32_t payload_len,
    int32_t *status_out,
    uint8_t **response_out,
    uint32_t *response_len_out)
{
    BridgeRequestHeader request;
    BridgeResponseHeader response;
    uint8_t *response_payload = NULL;

    *status_out = -1;
    *response_out = NULL;
    *response_len_out = 0;

    if (!connect_bridge_unlocked())
    {
        return 0;
    }

    request.magic = REQUEST_MAGIC;
    request.version = PROTOCOL_VERSION;
    request.opcode = opcode;
    request.payload_len = payload_len;

    if (!send_all_unlocked((const uint8_t *)&request, (uint32_t)sizeof(request)))
    {
        write_log_line("send header failed opcode=%u wsa=%d", (unsigned)opcode, WSAGetLastError());
        close_bridge_socket_unlocked();
        return 0;
    }
    if (payload_len > 0u && !send_all_unlocked((const uint8_t *)payload, payload_len))
    {
        write_log_line("send payload failed opcode=%u wsa=%d", (unsigned)opcode, WSAGetLastError());
        close_bridge_socket_unlocked();
        return 0;
    }
    if (!recv_all_unlocked((uint8_t *)&response, (uint32_t)sizeof(response)))
    {
        write_log_line("recv header failed opcode=%u wsa=%d", (unsigned)opcode, WSAGetLastError());
        close_bridge_socket_unlocked();
        return 0;
    }
    if (response.magic != RESPONSE_MAGIC || response.version != PROTOCOL_VERSION || response.opcode != opcode)
    {
        write_log_line(
            "bad response opcode=%u magic=0x%08x version=%u response_opcode=%u",
            (unsigned)opcode,
            (unsigned)response.magic,
            (unsigned)response.version,
            (unsigned)response.opcode);
        close_bridge_socket_unlocked();
        return 0;
    }
    if (response.payload_len > MAX_RESPONSE_BYTES)
    {
        write_log_line("response too large opcode=%u len=%u", (unsigned)opcode, (unsigned)response.payload_len);
        close_bridge_socket_unlocked();
        return 0;
    }
    if (response.payload_len > 0u)
    {
        response_payload = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, response.payload_len);
        if (response_payload == NULL)
        {
            write_log_line("HeapAlloc failed opcode=%u len=%u", (unsigned)opcode, (unsigned)response.payload_len);
            return 0;
        }
        if (!recv_all_unlocked(response_payload, response.payload_len))
        {
            write_log_line("recv payload failed opcode=%u wsa=%d", (unsigned)opcode, WSAGetLastError());
            HeapFree(GetProcessHeap(), 0, response_payload);
            close_bridge_socket_unlocked();
            return 0;
        }
    }

    *status_out = response.status;
    *response_out = response_payload;
    *response_len_out = response.payload_len;
    return 1;
}

static int32_t unpack_int32(const uint8_t *payload)
{
    int32_t value;
    (void)memcpy(&value, payload, sizeof(value));
    return value;
}

static uint32_t unpack_uint32(const uint8_t *payload)
{
    uint32_t value;
    (void)memcpy(&value, payload, sizeof(value));
    return value;
}

static void free_response_buffer(uint8_t *response_payload)
{
    if (response_payload != NULL)
    {
        HeapFree(GetProcessHeap(), 0, response_payload);
    }
}

__declspec(dllexport) int __stdcall EMGUSB_Open(int device_id)
{
    uint32_t payload = (uint32_t)device_id;
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int handle = -1;

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_OPEN, &payload, sizeof(payload), &status, &response_payload, &response_len))
    {
        if (status == 0 && response_len >= sizeof(int32_t))
        {
            handle = (int)unpack_int32(response_payload);
        }
        else
        {
            write_log_line(
                "Open failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    LeaveCriticalSection(&g_lock);

    write_log_line("Open device_id=%d -> %d", device_id, handle);
    return handle;
}

__declspec(dllexport) void __stdcall EMGUSB_Close(int handle)
{
    uint32_t payload = (uint32_t)handle;
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_CLOSE, &payload, sizeof(payload), &status, &response_payload, &response_len))
    {
        if (status != 0)
        {
            write_log_line(
                "Close failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
        close_bridge_socket_unlocked();
    }
    LeaveCriticalSection(&g_lock);

    write_log_line("Close handle=%d", handle);
}

__declspec(dllexport) int __stdcall EMGUSB_IsConnected(void)
{
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int connected = 0;

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_IS_CONNECTED, NULL, 0, &status, &response_payload, &response_len))
    {
        if (status == 0 && response_len >= sizeof(uint32_t))
        {
            connected = unpack_uint32(response_payload) != 0u ? 1 : 0;
        }
        else
        {
            write_log_line(
                "IsConnected failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    LeaveCriticalSection(&g_lock);

    write_log_line("IsConnected -> %d", connected);
    return connected;
}

__declspec(dllexport) int __stdcall EMGUSB_Write(int handle, const void *buffer, uint32_t length, uint32_t *written)
{
    uint8_t *request_payload;
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int success = 0;
    char preview[160];

    if (written != NULL)
    {
        *written = 0u;
    }

    request_payload = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, sizeof(uint32_t) * 2u + length);
    if (request_payload == NULL)
    {
        write_log_line("Write allocation failed len=%u", (unsigned)length);
        return 0;
    }

    (void)memcpy(request_payload, &handle, sizeof(uint32_t));
    (void)memcpy(request_payload + sizeof(uint32_t), &length, sizeof(uint32_t));
    if (length > 0u && buffer != NULL)
    {
        (void)memcpy(request_payload + sizeof(uint32_t) * 2u, buffer, length);
    }

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(
            OP_WRITE,
            request_payload,
            sizeof(uint32_t) * 2u + length,
            &status,
            &response_payload,
            &response_len))
    {
        if (status == 0 && response_len >= sizeof(uint32_t))
        {
            uint32_t response_written = unpack_uint32(response_payload);
            if (written != NULL)
            {
                *written = response_written;
            }
            success = 1;
        }
        else
        {
            write_log_line(
                "Write failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    LeaveCriticalSection(&g_lock);

    bytes_to_hex_preview((const uint8_t *)buffer, length, preview, sizeof(preview));
    write_log_line("Write handle=%d len=%u success=%d hex=%s", handle, (unsigned)length, success, preview);
    HeapFree(GetProcessHeap(), 0, request_payload);
    return success;
}

__declspec(dllexport) int __stdcall EMGUSB_Read(int handle, void *buffer, uint32_t length, uint32_t *read_length)
{
    uint32_t request_payload[2];
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int success = 0;
    char preview[160];

    if (read_length != NULL)
    {
        *read_length = 0u;
    }

    request_payload[0] = (uint32_t)handle;
    request_payload[1] = length;

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_READ, request_payload, sizeof(request_payload), &status, &response_payload, &response_len))
    {
        if (status == 0 && response_len >= sizeof(uint32_t))
        {
            uint32_t available = unpack_uint32(response_payload);
            uint32_t copied = available;
            if (copied > length)
            {
                copied = length;
            }
            if (response_len >= sizeof(uint32_t) + copied && copied > 0u && buffer != NULL)
            {
                (void)memcpy(buffer, response_payload + sizeof(uint32_t), copied);
            }
            if (read_length != NULL)
            {
                *read_length = copied;
            }
            success = 1;
            bytes_to_hex_preview(response_payload + sizeof(uint32_t), copied, preview, sizeof(preview));
        }
        else
        {
            preview[0] = '\0';
            write_log_line(
                "Read failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    else
    {
        preview[0] = '\0';
    }
    LeaveCriticalSection(&g_lock);

    write_log_line(
        "Read handle=%d max_len=%u success=%d out_len=%u hex=%s",
        handle,
        (unsigned)length,
        success,
        read_length != NULL ? (unsigned)*read_length : 0u,
        preview);
    return success;
}

__declspec(dllexport) int __stdcall EMGUSB_CheckInQue(int handle, uint32_t *available)
{
    uint32_t payload = (uint32_t)handle;
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int success = 0;
    uint32_t queue_bytes = 0u;

    if (available != NULL)
    {
        *available = 0u;
    }

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_CHECK_IN_QUE, &payload, sizeof(payload), &status, &response_payload, &response_len))
    {
        if (status == 0 && response_len >= sizeof(uint32_t))
        {
            queue_bytes = unpack_uint32(response_payload);
            if (available != NULL)
            {
                *available = queue_bytes;
            }
            success = 1;
        }
        else
        {
            write_log_line(
                "CheckInQue failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    LeaveCriticalSection(&g_lock);

    write_log_line("CheckInQue handle=%d success=%d available=%u", handle, success, (unsigned)queue_bytes);
    return success;
}

__declspec(dllexport) int __stdcall EMGUSB_FlushBuffer(int handle, uint32_t flush_tx, uint32_t flush_rx)
{
    uint32_t payload[3];
    int32_t status;
    uint8_t *response_payload;
    uint32_t response_len;
    int success = 0;

    payload[0] = (uint32_t)handle;
    payload[1] = flush_tx;
    payload[2] = flush_rx;

    EnterCriticalSection(&g_lock);
    if (bridge_request_unlocked(OP_FLUSH, payload, sizeof(payload), &status, &response_payload, &response_len))
    {
        if (status == 0)
        {
            success = 1;
        }
        else
        {
            write_log_line(
                "FlushBuffer failed status=%ld message=%.*s",
                (long)status,
                (int)response_len,
                response_len > 0u ? (const char *)response_payload : "");
        }
        free_response_buffer(response_payload);
    }
    LeaveCriticalSection(&g_lock);

    write_log_line("FlushBuffer handle=%d tx=%u rx=%u success=%d", handle, (unsigned)flush_tx, (unsigned)flush_rx, success);
    return success;
}

__declspec(dllexport) int __stdcall EMGUSB_SetBaudrate(uint32_t baudrate)
{
    g_baudrate = baudrate;
    write_log_line("SetBaudrate baud=%u", (unsigned)baudrate);
    return 1;
}

__declspec(dllexport) int __stdcall EMGUSB_SetTimeouts(uint32_t read_timeout_ms, uint32_t write_timeout_ms)
{
    g_read_timeout_ms = read_timeout_ms;
    g_write_timeout_ms = write_timeout_ms;
    write_log_line("SetTimeouts read_ms=%u write_ms=%u", (unsigned)read_timeout_ms, (unsigned)write_timeout_ms);
    return 1;
}

__declspec(dllexport) int __stdcall EMGUSB_GetTimeouts(uint32_t *read_timeout_ms, uint32_t *write_timeout_ms)
{
    if (read_timeout_ms != NULL)
    {
        *read_timeout_ms = g_read_timeout_ms;
    }
    if (write_timeout_ms != NULL)
    {
        *write_timeout_ms = g_write_timeout_ms;
    }
    write_log_line("GetTimeouts read_ms=%u write_ms=%u", (unsigned)g_read_timeout_ms, (unsigned)g_write_timeout_ms);
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved)
{
    (void)reserved;
    switch (reason)
    {
    case DLL_PROCESS_ATTACH:
        InitializeCriticalSection(&g_lock);
        g_lock_ready = 1;
        init_log_path(instance);
        write_log_line("DllMain attach");
        DisableThreadLibraryCalls(instance);
        break;
    case DLL_PROCESS_DETACH:
        if (g_lock_ready)
        {
            EnterCriticalSection(&g_lock);
            close_bridge_socket_unlocked();
            if (g_winsock_ready)
            {
                WSACleanup();
                g_winsock_ready = 0;
            }
            LeaveCriticalSection(&g_lock);
            DeleteCriticalSection(&g_lock);
            g_lock_ready = 0;
        }
        break;
    default:
        break;
    }
    return TRUE;
}