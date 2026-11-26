# Auth-Gated App Testing Playbook (Emergent Google Auth)

## Step 1: Create Test User & Session
mongosh --eval "
use('test_database');
var userId = 'test-user-' + Date.now();
var sessionToken = 'test_session_' + Date.now();
db.users.insertOne({user_id: userId, email: 'test.user.' + Date.now() + '@example.com', name: 'Test User', role: 'user', preferences: {language: 'en'}, created_at: new Date().toISOString()});
db.user_sessions.insertOne({user_id: userId, session_token: sessionToken, expires_at: new Date(Date.now()+7*24*60*60*1000).toISOString(), created_at: new Date().toISOString()});
print('Session token: ' + sessionToken);
"

## Step 2: API
curl -X GET "$API/api/auth/me" -H "Authorization: Bearer YOUR_SESSION_TOKEN"

## Step 3: Browser
await page.context.add_cookies([{"name": "session_token", "value": "YOUR_SESSION_TOKEN", "domain": "<host>", "path": "/", "httpOnly": True, "secure": True, "sameSite": "None"}])

## Checklist
- users.user_id custom id; sessions.user_id matches
- All queries exclude _id
- /api/auth/me returns user; dashboard loads without redirect
