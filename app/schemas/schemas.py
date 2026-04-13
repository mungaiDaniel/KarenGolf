from marshmallow import Schema

class UserSchema(Schema):
    class Meta:
        fields = ('id', 'fullName', 'email', 'password', 'user_role', 'created')


user_schema = UserSchema()
users_schema = UserSchema(many=True)
