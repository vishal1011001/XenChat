from .schemas import MessageModel, ConvCreateModel
from sqlmodel.ext.asyncio.session import AsyncSession
from typing import List
from sqlmodel import select, desc, asc, and_, delete
from src.db.models import User, Conversation, ConversationMember, Message, UserProfile
from datetime import datetime
import uuid

class ChatService():
    async def register_message(self, message: MessageModel, session: AsyncSession):
        '''
            saves a message into database
        '''
        msg = Message(**message)
        session.add(msg)
        await session.commit()
        await session.refresh(msg)
        return msg if msg else None
    
    async def delete_message(self, message_uid: uuid.UUID, session: AsyncSession):
        '''
            Delete a message from database (messsages table)
        '''
        statement = select(Message).where(Message.message_uid == message_uid)
        result = await session.exec(statement)
        msg = result.first()
        
        if not msg: 
            return 'message not found'
        
        await session.delete(msg)
        await session.commit()
        return 'message deleted'
    
    async def edit_message(self, update_message_data: dict, session: AsyncSession):
        '''
            Edits an existing message 
        '''
        message_uid = update_message_data['message_uid']
        
        statement1 = select(Message).where(Message.message_uid == message_uid)
        result = await session.exec(statement1)
        msg_to_update = result.first()
        
        msg_to_update.content = update_message_data['new_content']
        msg_to_update.edited_at = datetime.now()
        
        await session.commit()
        return msg_to_update
        
    async def conv_members(self, conv_uid: uuid.UUID, session: AsyncSession) -> List:
        '''
            Returns user_uid of all members of a conversation (conv_uid)
        '''
        statement = select(ConversationMember).where(ConversationMember.conv_uid == conv_uid)
        result = await session.exec(statement)
        member_uids = []
        for member in result:
            member_uids.append(member.user_uid)
        return member_uids
    
    
    async def get_all_conv_uids_of_user(self, user_uid: uuid.UUID, session: AsyncSession):
        '''
            Returns conv_uids of all conversations that user is a part of.
            Relation in use: ConversationMember
        '''
        statement_conv_uids = select(ConversationMember.conv_uid).where(ConversationMember.user_uid == user_uid)
        result = await session.exec(statement_conv_uids)
        
        #converting sql result object instance to python iterable
        conv_uids = [row[0] if isinstance(row, tuple) else row for row in result.all()]

        return conv_uids if conv_uids else []
    
    
    async def get_all_chats_of_user(self, user_uid: uuid.UUID, session: AsyncSession):
        '''
            Get all messages that belong to a user.
            Fetched during app startup on frontend (initialize)
        '''
        # Get all conv_uids that user is a part of
        conv_uids = await self.get_all_conv_uids_of_user(user_uid, session)

        
        # All conversations with metadata and members' data(usernames + last_read_at)
        all_conversations = []
        for conv_uid in conv_uids:
            # for member usernames of each conv + last_read_at of each member
            statement_members = select(
                User.user_uid,
                User.username,
                ConversationMember.last_read_at,
                UserProfile.pfp_file_uid,
                UserProfile.about
            ).join(
                ConversationMember,
                ConversationMember.user_uid == User.user_uid
            ).outerjoin(
                UserProfile, UserProfile.user_uid == User.user_uid
            ).where(
                ConversationMember.conv_uid == conv_uid
            )
            
            members_result = await session.exec(statement_members)
            members_result = members_result.all()
            
            members = [
                {
                    "user_uid": user_uid,
                    "username": username,
                    "last_read_at": last_read_at,
                    "pfp_file_uid": pfp_file_uid,
                    "about": about
                } 
                for user_uid, username, last_read_at, pfp_file_uid, about in members_result
            ]           
            
            # metadata of each conv
            statement_conv_metadata = select(Conversation).where(Conversation.conv_uid == conv_uid)
            conv_metadata_result = await session.exec(statement_conv_metadata)
            
            #last_message of a conversation
            statement_last_message = select(Message).where(Message.conv_uid == conv_uid).order_by(desc(Message.sent_at))
            last_message = await session.exec(statement_last_message)
            
            all_conversations.append({
                "conv_uid": conv_uid,
                "conv_metadata": conv_metadata_result.first(),
                "members": members,
                "last_message": last_message.first()
            })

        # get all messages of a user (sent/received)
        messages = await self.get_messages_of_user(conv_uids, session)
        
        return {
            "conversations": all_conversations,
            "messages": messages
        }
    
    
    async def get_messages_of_user(self, conv_uids: List[uuid.UUID], session: AsyncSession):
        '''
            Get all messages that belong to a user (as sender or receiver both)
        '''
        statement_messages = select(Message).where(Message.conv_uid.in_(conv_uids)).order_by(asc(Message.sent_at))
        message_result = await session.exec(statement_messages)
        
        return message_result.all()
        
    
    async def get_messages_of_conv(self, conv_uid: uuid.UUID, session: AsyncSession):
        '''
            Get all messages that belongs to a conversation
        '''
        statement_messages = select(Message).where(Message.conv_uid == conv_uid).order_by(asc(Message.sent_at))
        message_result = await session.exec(statement_messages)
        
        return message_result.all()
        
    
    
    async def create_conversation(self, conv_create_data: ConvCreateModel, user_uid_of_creator: uuid.UUID, session: AsyncSession):
        '''
            Creates a new conversation - dm or group chat
        '''
        
        # extracting data
        conv_create_dict = conv_create_data.model_dump()
        users = conv_create_dict['users']
        converstion_metadata = conv_create_dict['conversation_metadata']
        
        # fasle id conv creation check
        creator_username = users[0]['username']
        false_id = await self.fasle_id_creator_check(creator_username, user_uid_of_creator, session)
        if false_id:
            return "unauthorized"
        
        # creating conversation
        conversation = Conversation(**converstion_metadata)
        session.add(conversation)
        await session.commit()

        # Database operation
        # creating entries in conversation_member table
        conv_uid = conversation.conv_uid
        read_time = datetime.now()
        for user in users:
            username = user['username']
            statement1 = select(User.user_uid).where(User.username == username)
            res = await session.exec(statement1)
            user["user_uid"] = res.first()
            user["conv_uid"] = conv_uid
            user["last_read_at"] = read_time
            
            member = ConversationMember(**user)
            session.add(member)
            
        await session.commit()
        
        # Response 
        # returning response after conversation creation
        members = []
        for user in users:
            user_to_add = {
                "user_uid": str(user['user_uid']),
                "username": user['username'],
                "last_read_at": str(read_time),
            }
            members.append(user_to_add)
        
        conversation_response = {
            "req": "create_conv",
            "conv_uid": str(conv_uid),
            "conv_metadata": {
                "conv_type": conversation.conv_type,
                "member_count": conversation.member_count,
                "created_at": str(conversation.created_at),
                "updated_at": str(conversation.updated_at)
            },
            "members": members
        }
        
        return conversation_response
    
        
    async def fasle_id_creator_check(self, creator_username: uuid.UUID, user_uid_of_creator: uuid.UUID, session: AsyncSession):
        '''
            Checks if a user is trying to create a conversation between 2 users w/o himself being involved
        '''
        statement0 = select(User.user_uid).where(User.username == creator_username)
        res = await session.exec(statement0)
        creator_user_uid = str(res.first())
        
        return True if (creator_user_uid != user_uid_of_creator) else False;
    
    async def update_last_read(self, conversation_uid: uuid.UUID, user_uid: uuid.UUID, read_time: datetime, session: AsyncSession):
        '''
            Updates last_read_at of a conv-user row in conversation_member table.
        '''
        statement0 = select(ConversationMember).where(and_(ConversationMember.conv_uid == conversation_uid, ConversationMember.user_uid == user_uid))
        res = await session.exec(statement0)
        conv_mem_to_update = res.first()
        
        conv_mem_to_update.last_read_at = read_time
        await session.commit()
        
    async def delete_conversation(self, user_uid: uuid.UUID, conversation_uid: uuid.UUID, session: AsyncSession):
        '''
            Deleted a conversation, it's metadata and all messages of that conversation
        '''
        statement0 = delete(Message).where(Message.conv_uid == conversation_uid)
        statement1 = delete(ConversationMember).where(ConversationMember.conv_uid == conversation_uid)
        statement2 = delete(Conversation).where(Conversation.conv_uid == conversation_uid)
        
        await session.exec(statement0)
        await session.exec(statement1)
        await session.exec(statement2)
        await session.commit()
        return {
            'req': 'delete_conv',
            'conv_uid': str(conversation_uid)
        }
        
    async def user_is_member_of_conv(self, user_uid: uuid.UUID, conversation_uid: uuid.UUID, session: AsyncSession):
        '''
            Check if giver user (uid) is a member of a given conversation (uid)
        '''
        statement0 = select(ConversationMember).where(and_(ConversationMember.conv_uid == conversation_uid, ConversationMember.user_uid == user_uid))
        result = await session.exec(statement0)
        result = result.first()
        print(result)
        return True if result else False
    
    async def get_last_limited_messages_of_conv(self, conv_uid: uuid.UUID, session: AsyncSession, limit: int = 100):
        '''
            Return some number of last messages from a conversation
        '''
        statement = select(Message).where(Message.conv_uid == conv_uid).order_by(asc(Message.sent_at)).limit(limit)
        res = await session.exec(statement)
        return res.all()
    
    async def get_usernames(self, conv_uid: uuid.UUID, session: AsyncSession):
        '''
        '''
        statement = (
            select(User)
            .join(ConversationMember, ConversationMember.user_uid == User.user_uid)
            .where(ConversationMember.conv_uid == conv_uid)
        )
        result = await session.exec(statement)
        
        res_dict = {}
        for r in result:
            res_dict[r.user_uid] = r.username
        
        return res_dict
    
    # CLEARING CHAT:
    async def clear_chat(self, conv_uid: uuid.UUID, session: AsyncSession):
        '''
            Deletes all messages in a conversation, but not the conversation instance
        '''
        statement = delete(Message).where(
            Message.conv_uid == conv_uid
        )

        await session.exec(statement)
        await session.commit()