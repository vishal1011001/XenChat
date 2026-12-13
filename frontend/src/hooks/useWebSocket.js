import { useRef, useEffect } from "react";
import { markConversationReadLocally, updateLastMessage, clearChat } from "./utils";
import { HOSTED_SOCKET_URL, LOCAL_SOCKET_URL } from "../URLs/endpoints";

export function useWebSocket(userUid, setConversations, setMessages, activeConvUidRef) {
    const socketRef = useRef(null);
    const isLocal = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
    
    useEffect(() => {
        const socket = new WebSocket(
            `${isLocal ? `${LOCAL_SOCKET_URL}/${userUid}` : `${HOSTED_SOCKET_URL}/${userUid}`}`
        )
        socketRef.current = socket;

        socket.onopen = () => {
            console.log('websocket connection established');
        }

        socket.onmessage = (event) => {
            const data = JSON.parse(event.data);

            if (data.req === 'send_msg') {
                delete data.req;

                if (data.conv_uid === activeConvUidRef.current) {
                    sendMessage({
                        req: 'update_last_read',
                        conv_uid: data.conv_uid,
                        user_uid: userUid
                    })
                }

                updateLastMessage(setConversations, data);
                setMessages(prevM => [...prevM, data]);
            } else if (data.req == 'edit_msg') {
                setMessages(prevM => prevM.map(msg => (
                    msg.message_uid === data.message_uid ? {...msg, content: data.new_content, edited_at: data.edited_at} : msg
                )))
            } else if (data.req === 'delete_msg') {
                const message_uid = data.message_uid;
                setMessages(prevM => prevM.filter(msg => msg.message_uid !== message_uid));
            } else if (data.req === 'create_conv') {
                delete data.req
                setConversations(prev => [data, ...prev]);
            } else if (data.req === 'update_last_read') {
                markConversationReadLocally(setConversations, data.conv_uid, data.read_time, data.user_uid);
            } else if (data.req === 'delete_conv') {
                setConversations(prev => prev.filter(conv => conv.conv_uid !== data.conv_uid))
            } else if (data.req === 'clear_chat') {
                clearChat(setMessages, data.conv_uid);
            }
        }

        socket.onerror = (error) => {
            console.log("Websocket error:", error);
        }

        socket.onclose = () => {
            console.log("websocket disconnected");
        }

        return () => {
            socket.close();
            socketRef.current = null;
        }

    }, [userUid]);

    const sendMessage = (data) => {
        if (socketRef.current?.readyState === WebSocket.OPEN) {
            socketRef.current.send(
                JSON.stringify(data)
            );
        }
    }

    return sendMessage;
}