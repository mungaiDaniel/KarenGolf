from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.utils.responses import (
    m_return, SUCCESS, NOT_FOUND_404, INVALID_INPUT_422,
    NO_INPUT_400, PERMISSION_DENIED, SERVER_ERROR_500,
)
from app.chat.controllers import ChatController
from app.utils.decorators import role_required, admin_required, consent_required

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')


@chat_bp.route('/channels', methods=['POST'])
@jwt_required()
@admin_required
def create_channel():
    creator_id = get_jwt_identity()
    data = request.get_json(silent=True)
    if not data:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'], message="Body required.")
    try:
        channel = ChatController.create_channel(creator_id, data)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="Channel created.", value=channel.to_dict())


@chat_bp.route('/channels/academy/<string:academy_id>', methods=['GET'])
@jwt_required()
def get_channels(academy_id):
    user_id = get_jwt_identity()
    try:
        channels = ChatController.get_channels(academy_id, user_id)
    except (ValueError, PermissionError) as e:
        return m_return(http_code=PERMISSION_DENIED['http_code'],
                        code=PERMISSION_DENIED['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=channels)


@chat_bp.route('/channels/<string:channel_id>/messages', methods=['POST'])
@jwt_required()
@consent_required
def send_message(channel_id):
    sender_id = get_jwt_identity()
    data = request.get_json(silent=True) or {}
    content = data.get('content', '').strip()
    if not content:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'],
                        message="Message content is required.")
    try:
        msg = ChatController.send_message(channel_id, sender_id, content)
    except PermissionError as e:
        return m_return(http_code=PERMISSION_DENIED['http_code'],
                        code=PERMISSION_DENIED['code'], message=str(e))
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="Message sent.", value=msg.to_dict())


@chat_bp.route('/channels/<string:channel_id>/messages', methods=['GET'])
@jwt_required()
def get_messages(channel_id):
    user_id   = get_jwt_identity()
    limit     = min(int(request.args.get('limit', 50)), 100)
    before_id = request.args.get('before_id', None)
    try:
        messages = ChatController.get_messages(
            channel_id, user_id, limit, before_id
        )
    except PermissionError as e:
        return m_return(http_code=PERMISSION_DENIED['http_code'],
                        code=PERMISSION_DENIED['code'], message=str(e))
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=messages)