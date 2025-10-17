"""Examples of integrating expanded notifications into existing routers.

This file shows how to add notification triggers to existing endpoints.
Copy these patterns into your actual routers.
"""

# ===== ANNOUNCEMENTS INTEGRATION EXAMPLE =====

# Add this to routers/announcements/announcements_router.py

"""
from services.notifications.integrator import notification_integrator

@router.post("/")
async def create_announcement(
    announcement_data: AnnouncementCreate,
    current_user: dict = Depends(get_current_user)
):
    # ... existing announcement creation logic ...
    
    # After successful creation, send notifications
    try:
        # Get all users who should receive announcements
        users_response = supabase.table("students").select("user_id").execute()
        user_ids = [user["user_id"] for user in users_response.data if user["user_id"]]
        
        # Send announcement notifications
        notification_integrator.notify_new_announcement(
            user_ids=user_ids,
            announcement_id=str(new_announcement["id"]),
            title=announcement_data.title,
            preview=announcement_data.content[:100],
            is_urgent=announcement_data.priority == "urgent"
        )
        
        print(f"[INFO] Sent announcement notifications to {len(user_ids)} users")
        
    except Exception as e:
        print(f"[WARN] Failed to send announcement notifications: {e}")
    
    return new_announcement
"""

# ===== COURSES INTEGRATION EXAMPLE =====

# Add this to routers/courses/courses_router.py

"""
from services.notifications.integrator import notification_integrator

@router.post("/{course_id}/assignments")
async def create_assignment(
    course_id: str,
    assignment_data: AssignmentCreate,
    current_user: dict = Depends(get_current_user)
):
    # ... existing assignment creation logic ...
    
    # After successful creation, notify enrolled students
    try:
        # Get enrolled students for this course
        enrollments = supabase.table("course_enrollments").select("user_id").eq("course_id", course_id).execute()
        student_ids = [enrollment["user_id"] for enrollment in enrollments.data]
        
        # Get course details
        course = supabase.table("courses").select("title").eq("id", course_id).single().execute()
        course_name = course.data["title"] if course.data else "Unknown Course"
        
        # Send assignment notifications
        notification_integrator.notify_new_assignment(
            user_ids=student_ids,
            course_id=course_id,
            course_name=course_name,
            assignment_id=str(new_assignment["id"]),
            assignment_title=assignment_data.title,
            due_date=assignment_data.due_date.strftime("%B %d, %Y")
        )
        
        print(f"[INFO] Sent assignment notifications to {len(student_ids)} students")
        
    except Exception as e:
        print(f"[WARN] Failed to send assignment notifications: {e}")
    
    return new_assignment

@router.put("/{course_id}/assignments/{assignment_id}/grade")
async def grade_assignment(
    course_id: str,
    assignment_id: str,
    grade_data: GradeUpdate,
    current_user: dict = Depends(get_current_user)
):
    # ... existing grading logic ...
    
    # After successful grading, notify the student
    try:
        # Get assignment details
        assignment = supabase.table("assignments").select("title, user_id").eq("id", assignment_id).single().execute()
        
        if assignment.data:
            student_id = assignment.data["user_id"]
            assignment_title = assignment.data["title"]
            
            # Send grade notification
            notification_integrator.notify_assignment_graded(
                user_id=student_id,
                course_id=course_id,
                assignment_title=assignment_title,
                score=f"{grade_data.score}/{grade_data.max_score} ({grade_data.percentage}%)"
            )
            
            print(f"[INFO] Sent grade notification to student {student_id}")
        
    except Exception as e:
        print(f"[WARN] Failed to send grade notification: {e}")
    
    return updated_grade
"""

# ===== BLOG INTEGRATION EXAMPLE =====

# Add this to routers/blog/blog_router.py

"""
from services.notifications.integrator import notification_integrator

@router.post("/{post_id}/comments")
async def create_comment(
    post_id: str,
    comment_data: CommentCreate,
    current_user: dict = Depends(get_current_user)
):
    # ... existing comment creation logic ...
    
    # After successful comment creation, notify post author
    try:
        # Get post details and author
        post = supabase.table("blog_posts").select("title, author_id").eq("id", post_id).single().execute()
        
        if post.data and post.data["author_id"] != current_user["id"]:
            # Don't notify if commenting on own post
            notification_integrator.notify_blog_comment(
                post_author_id=post.data["author_id"],
                commenter_name=current_user.get("first_name", "Someone"),
                post_id=post_id,
                post_title=post.data["title"],
                comment_id=str(new_comment["id"]),
                comment_preview=comment_data.content[:100]
            )
            
            print(f"[INFO] Sent blog comment notification to author {post.data['author_id']}")
        
    except Exception as e:
        print(f"[WARN] Failed to send blog comment notification: {e}")
    
    return new_comment
"""

# ===== EVENTS INTEGRATION EXAMPLE =====

# Add this to routers/events/events_router.py

"""
from services.notifications.integrator import notification_integrator
from datetime import datetime, timedelta

@router.post("/")
async def create_event(
    event_data: EventCreate,
    current_user: dict = Depends(get_current_user)
):
    # ... existing event creation logic ...
    
    # If event is happening soon, send immediate notifications
    try:
        event_date = datetime.fromisoformat(event_data.date)
        time_until_event = event_date - datetime.now()
        
        if time_until_event <= timedelta(days=7):  # Event within a week
            # Get all users (or specific target audience)
            users_response = supabase.table("students").select("user_id").execute()
            user_ids = [user["user_id"] for user in users_response.data if user["user_id"]]
            
            # Send event notifications
            notification_integrator.notify_event_reminder(
                user_ids=user_ids,
                event_id=str(new_event["id"]),
                event_title=event_data.title,
                time_until=f"in {time_until_event.days} days",
                location=event_data.location or "TBD"
            )
            
            print(f"[INFO] Sent event notifications to {len(user_ids)} users")
        
    except Exception as e:
        print(f"[WARN] Failed to send event notifications: {e}")
    
    return new_event

# Background task for event reminders
@router.post("/send-reminders")
async def send_event_reminders(
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_admin)
):
    # Get events happening in the next 24 hours
    tomorrow = (datetime.now() + timedelta(days=1)).isoformat()
    today = datetime.now().isoformat()
    
    events = supabase.table("events").select("*").gte("date", today).lte("date", tomorrow).execute()
    
    for event in events.data:
        try:
            # Get registered users for this event
            registrations = supabase.table("event_registrations").select("user_id").eq("event_id", event["id"]).execute()
            user_ids = [reg["user_id"] for reg in registrations.data]
            
            if user_ids:
                notification_integrator.notify_event_reminder(
                    user_ids=user_ids,
                    event_id=str(event["id"]),
                    event_title=event["title"],
                    time_until="tomorrow",
                    location=event.get("location", "TBD")
                )
                
                print(f"[INFO] Sent reminders for event '{event['title']}' to {len(user_ids)} users")
        
        except Exception as e:
            print(f"[WARN] Failed to send reminders for event {event['id']}: {e}")
    
    return {"message": "Event reminders sent"}
"""

# ===== SECURITY INTEGRATION EXAMPLE =====

# Add this to auth/router.py

"""
from services.notifications.integrator import notification_integrator

@router.post("/reset-password")
async def reset_password(reset_data: PasswordResetRequest):
    # ... existing password reset logic ...
    
    # After successful password reset, notify user
    try:
        notification_integrator.notify_password_reset(user_id=user_id)
        print(f"[INFO] Sent password reset notification to user {user_id}")
        
    except Exception as e:
        print(f"[WARN] Failed to send password reset notification: {e}")
    
    return {"message": "Password reset successful"}

@router.post("/login")
async def login(login_data: LoginRequest, request: Request):
    # ... existing login logic ...
    
    # After successful login, check if new device
    try:
        user_agent = request.headers.get("user-agent", "Unknown device")
        # Simple new device detection (you might want more sophisticated logic)
        
        if is_new_device(user_id, user_agent):
            notification_integrator.notify_new_device_login(
                user_id=user_id,
                device_info=user_agent[:100],
                location="Unknown"  # You might integrate with IP geolocation
            )
            
            print(f"[INFO] Sent new device login notification to user {user_id}")
        
    except Exception as e:
        print(f"[WARN] Failed to send new device notification: {e}")
    
    return login_response
"""

print("=== NOTIFICATION INTEGRATION EXAMPLES ===")
print("Copy the relevant patterns above into your actual routers to enable notifications!")
print("Remember to:")
print("1. Import notification_integrator in your router files")
print("2. Add try/catch blocks around notification calls")
print("3. Get the relevant user IDs for your use case")
print("4. Pass the correct template variables")
print("5. Test the notifications work as expected")