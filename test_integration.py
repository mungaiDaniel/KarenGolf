#!/usr/bin/env python
"""
Integration test script for KCC Junior Golf Platform Backend
Validates all 17 modules and their endpoints are properly registered.
"""

import sys
import io

# Fix Windows terminal encoding issues
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from main import create_app
from config import DevelopmentConfig


def test_module_imports():
    """Test that all modules can be imported successfully."""
    print("\n" + "="*70)
    print("TESTING MODULE IMPORTS")
    print("="*70)
    
    modules = [
        ("Auth", "app.auth.model"),
        ("Course", "app.course.model"),
        ("Scorecard", "app.scorecard.model"),
        ("Evaluation", "app.evaluation.model"),
        ("Consent", "app.consent.model"),
        ("Academy", "app.academy.model"),
        ("KCC Member", "app.kcc_member.model"),
        ("Event", "app.event.model"),
        ("Tournament", "app.tournament.model"),
        ("Chat", "app.chat.model"),
        ("Announcement", "app.announcement.model"),
        ("Jobs", "app.jobs.scheduler"),
        ("Notifications", "app.notifications.mailer"),
    ]
    
    success_count = 0
    for module_name, module_path in modules:
        try:
            __import__(module_path)
            print(f"[OK] {module_name:20} - OK")
            success_count += 1
        except ImportError as e:
            print(f"[FAIL] {module_name:20} - FAILED: {e}")
    
    print(f"\n{success_count}/{len(modules)} modules imported successfully")
    return success_count == len(modules)


def test_app_creation():
    """Test that Flask app is created successfully."""
    print("\n" + "="*70)
    print("TESTING APP CREATION")
    print("="*70)
    
    try:
        app = create_app(DevelopmentConfig)
        print("[OK] Flask app created successfully")
        return app
    except Exception as e:
        print(f"[FAIL] App creation failed: {e}")
        return None


def test_blueprints(app):
    """Test that all blueprints are registered."""
    print("\n" + "="*70)
    print("TESTING BLUEPRINT REGISTRATION")
    print("="*70)
    
    expected_blueprints = [
        'auth_bp',
        'course_bp',
        'scorecard_bp',
        'handicap_bp',
        'evaluation_bp',
        'academy_bp',
        'kcc_member_bp',
        'event_bp',
        'tournament_bp',
        'chat_bp',
        'announcement_bp',
        'admin_bp'
    ]
    
    registered = [bp.name for bp in app.blueprints.values()]
    success_count = 0
    
    for bp_name in expected_blueprints:
        if bp_name in registered:
            print(f"[OK] {bp_name:20} - Registered")
            success_count += 1
        else:
            print(f"[FAIL] {bp_name:20} - NOT registered")
    
    print(f"\n{success_count}/{len(expected_blueprints)} blueprints registered")
    return success_count == len(expected_blueprints)


def test_routes(app):
    """Count and validate all registered routes."""
    print("\n" + "="*70)
    print("TESTING ROUTE REGISTRATION")
    print("="*70)
    
    routes_by_module = {}
    
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        
        # Extract module name from endpoint
        endpoint_parts = rule.endpoint.split('.')
        module = endpoint_parts[0] if endpoint_parts else 'unknown'
        
        if module not in routes_by_module:
            routes_by_module[module] = []
        
        routes_by_module[module].append({
            'method': ','.join(sorted(rule.methods - {'OPTIONS', 'HEAD'})),
            'path': rule.rule,
            'endpoint': rule.endpoint
        })
    
    # Display routes by module
    total_routes = 0
    for module in sorted(routes_by_module.keys()):
        routes = routes_by_module[module]
        print(f"\n{module}:")
        for route in sorted(routes, key=lambda r: r['path']):
            method = route['method']
            path = route['path']
            print(f"  {method:15} {path}")
            total_routes += 1
    
    print(f"\n[OK] Total routes registered: {total_routes}")
    return total_routes > 50  # Expecting many routes


def test_database_models(app):
    """Test that all model modules are importable."""
    print("\n" + "="*70)
    print("TESTING DATABASE MODELS")
    print("="*70)
    
    model_imports = {
        'User': "from app.auth.model import User",
        'TokenBlocklist': "from app.auth.model import TokenBlocklist",
        'Course': "from app.course.model import Course",
        'Tee': "from app.course.model import Tee",
        'Hole': "from app.course.model import Hole",
        'Scorecard': "from app.scorecard.model import Scorecard",
        'HoleScore': "from app.scorecard.model import HoleScore",
        'Evaluation': "from app.evaluation.model import Evaluation",
        'CoachEvaluation': "from app.evaluation.model import CoachEvaluation",
        'ParentChildMap': "from app.consent.model import ParentChildMap",
        'Academy': "from app.academy.model import Academy",
        'AcademyCoach': "from app.academy.model import AcademyCoach",
        'AcademyMember': "from app.academy.model import AcademyMember",
        'KccMember': "from app.kcc_member.model import KccMember",
        'Event': "from app.event.model import Event",
        'EventRSVP': "from app.event.model import EventRSVP",
        'Attendance': "from app.event.model import Attendance",
        'Tournament': "from app.tournament.model import Tournament",
        'TournamentEntry': "from app.tournament.model import TournamentEntry",
        'Leaderboard': "from app.tournament.model import Leaderboard",
        'Channel': "from app.chat.model import Channel",
        'Message': "from app.chat.model import Message",
        'Announcement': "from app.announcement.model import Announcement",
    }
    
    success_count = 0
    for model_name, import_stmt in model_imports.items():
        try:
            exec(import_stmt)
            print(f"[OK] {model_name:20} - OK")
            success_count += 1
        except ImportError as e:
            print(f"[FAIL] {model_name:20} - FAILED: {e}")
    
    print(f"\n{success_count}/{len(model_imports)} expected models found")
    return success_count == len(model_imports)


def main():
    """Run all validation tests."""
    print("\n" + "="*70)
    print("KCC JUNIOR GOLF PLATFORM - BACKEND VALIDATION")
    print("="*70)
    
    results = {}
    
    # Test 1: Module imports
    results['modules'] = test_module_imports()
    
    # Test 2: App creation
    app = test_app_creation()
    if not app:
        print("\n[FAIL] Cannot continue without app instance")
        return
    
    # Test 3: Blueprints
    results['blueprints'] = test_blueprints(app)
    
    # Test 4: Routes
    results['routes'] = test_routes(app)
    
    # Test 5: Database models
    results['models'] = test_database_models(app)
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "[OK] PASS" if result else "[FAIL] FAIL"
        print(f"{test_name:20} {status}")
    
    print(f"\nOverall: {passed}/{total} test suites passed")
    
    if passed == total:
        print("\n[OK] ALL TESTS PASSED - Backend is properly configured!")
    else:
        print("\n[FAIL] Some tests failed - Review configuration")


if __name__ == '__main__':
    main()
