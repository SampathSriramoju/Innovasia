"""add_direct_messaging_and_notifications

Revision ID: b2f8e4a1c903
Revises: 0a1c5907e547
Create Date: 2026-12-07 16:55:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'b2f8e4a1c903'
down_revision: Union[str, Sequence[str], None] = '0a1c5907e547'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'direct_conversations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('farmer_id', sa.String(length=36), nullable=False),
        sa.Column('officer_id', sa.String(length=36), nullable=False),
        sa.Column('related_ticket_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['farmer_id'], ['users.id']),
        sa.ForeignKeyConstraint(['officer_id'], ['users.id']),
        sa.ForeignKeyConstraint(['related_ticket_id'], ['agricultural_tickets.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('farmer_id', 'officer_id', name='uq_direct_conv_farmer_officer'),
    )
    op.create_index(op.f('ix_direct_conversations_farmer_id'), 'direct_conversations', ['farmer_id'])
    op.create_index(op.f('ix_direct_conversations_officer_id'), 'direct_conversations', ['officer_id'])
    op.create_index(op.f('ix_direct_conversations_related_ticket_id'), 'direct_conversations', ['related_ticket_id'])
    op.create_index(op.f('ix_direct_conversations_last_message_at'), 'direct_conversations', ['last_message_at'])

    op.create_table(
        'direct_messages',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('conversation_id', sa.String(length=36), nullable=False),
        sa.Column('sender_id', sa.String(length=36), nullable=False),
        sa.Column('sender_role', sa.String(length=30), nullable=False),
        sa.Column('message_text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['conversation_id'], ['direct_conversations.id']),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_direct_messages_conversation_id'), 'direct_messages', ['conversation_id'])
    op.create_index(op.f('ix_direct_messages_sender_id'), 'direct_messages', ['sender_id'])
    op.create_index(op.f('ix_direct_messages_created_at'), 'direct_messages', ['created_at'])

    op.create_table(
        'user_notifications',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('type', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('conversation_id', sa.String(length=36), nullable=True),
        sa.Column('is_read', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['direct_conversations.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_user_notifications_user_id'), 'user_notifications', ['user_id'])
    op.create_index(op.f('ix_user_notifications_conversation_id'), 'user_notifications', ['conversation_id'])
    op.create_index(op.f('ix_user_notifications_is_read'), 'user_notifications', ['is_read'])
    op.create_index(op.f('ix_user_notifications_created_at'), 'user_notifications', ['created_at'])

    op.create_table(
        'device_tokens',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('token', sa.String(length=512), nullable=False),
        sa.Column('platform', sa.String(length=20), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token'),
    )
    op.create_index(op.f('ix_device_tokens_user_id'), 'device_tokens', ['user_id'])


def downgrade() -> None:
    op.drop_table('device_tokens')
    op.drop_table('user_notifications')
    op.drop_table('direct_messages')
    op.drop_table('direct_conversations')
