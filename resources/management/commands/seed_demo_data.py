from django.core.management.base import BaseCommand

from resources.models import Classroom, Gadget


class Command(BaseCommand):
    help = "Seeds sample University Classrooms and Gadgets (idempotent, contains zero credentials)."

    def handle(self, *args, **options):
        sample_rooms = [
            {
                "code": "AMPHI-A",
                "name": "Isaac Newton Main Amphitheater",
                "floor": 0,
                "capacity": 240,
                "room_type": Classroom.RoomType.AMPHITHEATER,
                "has_projector": True,
                "has_smartboard": True,
                "has_air_conditioning": True,
                "has_lab_workstations": False,
                "status": Classroom.Status.OPERATIONAL,
                "description": "Tiered main lecture hall with dual laser projection and wireless microphone podium.",
            },
            {
                "code": "CS-LAB-01",
                "name": "Alan Turing Systems Laboratory",
                "floor": 2,
                "capacity": 36,
                "room_type": Classroom.RoomType.COMPUTER_LAB,
                "has_projector": True,
                "has_smartboard": True,
                "has_air_conditioning": True,
                "has_lab_workstations": True,
                "status": Classroom.Status.OPERATIONAL,
                "description": "Equipped with 36 Linux/Windows dual-boot workstations and gigabit lab network.",
            },
            {
                "code": "PHY-LAB-02",
                "name": "Marie Curie Optics & Electronics Lab",
                "floor": 1,
                "capacity": 24,
                "room_type": Classroom.RoomType.SCIENCE_LAB,
                "has_projector": False,
                "has_smartboard": True,
                "has_air_conditioning": True,
                "has_lab_workstations": True,
                "status": Classroom.Status.OPERATIONAL,
                "description": "Anti-static lab benches with regulated DC power supplies and optical rails.",
            },
            {
                "code": "B1-104",
                "name": "Ada Lovelace Lecture Classroom",
                "floor": 1,
                "capacity": 50,
                "room_type": Classroom.RoomType.LECTURE_ROOM,
                "has_projector": False,
                "has_smartboard": True,
                "has_air_conditioning": True,
                "has_lab_workstations": False,
                "status": Classroom.Status.OPERATIONAL,
                "description": "Bright lecture room with panoramic whiteboard; pair with a portable video projector if needed.",
            },
        ]

        sample_gadgets = [
            {
                "inventory_code": "PROJ-EPSON-01",
                "name": "Portable Full HD Laser Video Projector",
                "category": Gadget.Category.VIDEO_PROJECTOR,
                "brand_model": "Epson EB-FH52 1080p",
                "storage_location": "Central IT Desk - Building A, Room 004",
                "status": Gadget.Status.AVAILABLE,
                "condition_status": Gadget.ConditionStatus.EXCELLENT,
                "specifications": "4000 lumens, HDMI & USB-C cables, remote presenter clicker, carrying case.",
                "safety_and_usage_notes": "Allow 2 minutes cool-down before unplugging power cord.",
            },
            {
                "inventory_code": "PROJ-BENQ-02",
                "name": "Short-Throw Seminar Video Projector",
                "category": Gadget.Category.VIDEO_PROJECTOR,
                "brand_model": "BenQ TH671ST Short-Throw",
                "storage_location": "Central IT Desk - Building A, Room 004",
                "status": Gadget.Status.AVAILABLE,
                "condition_status": Gadget.ConditionStatus.GOOD,
                "specifications": "Short-throw lens ideal for smaller seminar classrooms; includes HDMI adapter ring.",
                "safety_and_usage_notes": "Do not stare directly into projector beam during lectures.",
            },
            {
                "inventory_code": "LAB-OSC-01",
                "name": "Digital Storage Oscilloscope Kit",
                "category": Gadget.Category.LAB_EQUIPMENT,
                "brand_model": "Tektronix TBS1102C 100MHz",
                "storage_location": "Physics Equipment Vault - Pavilion C, Room 101",
                "status": Gadget.Status.AVAILABLE,
                "condition_status": Gadget.ConditionStatus.EXCELLENT,
                "specifications": "2-channel 100 MHz bandwidth, 1 GS/s sample rate, two 10x passive probes included.",
                "safety_and_usage_notes": "Verify probe attenuation and grounding clip before connecting to active circuits (max 300V RMS).",
            },
            {
                "inventory_code": "LAB-MIC-04",
                "name": "Trinocular Research Microscope",
                "category": Gadget.Category.MEASUREMENT_DEVICE,
                "brand_model": "Olympus CX43 LED Microscope",
                "storage_location": "Life Sciences Prep Room - Building D, Room 012",
                "status": Gadget.Status.AVAILABLE,
                "condition_status": Gadget.ConditionStatus.GOOD,
                "specifications": "4x, 10x, 40x, 100x oil-immersion objectives with HDMI camera mount.",
                "safety_and_usage_notes": "Carry with both hands supporting arm and base; clean 100x objective with lens paper only.",
            },
        ]

        created_rooms = 0
        for item in sample_rooms:
            if not Classroom.all_objects.filter(code=item["code"]).exists():
                Classroom.objects.create(**item)
                created_rooms += 1

        created_gadgets = 0
        phy_lab = Classroom.objects.filter(code="PHY-LAB-02").first()
        b1_room = Classroom.objects.filter(code="B1-104").first()
        room_assignments = {
            "LAB-OSC-01": phy_lab,
            "PROJ-BENQ-02": b1_room,
        }
        for item in sample_gadgets:
            if not Gadget.all_objects.filter(inventory_code=item["inventory_code"]).exists():
                Gadget.objects.create(
                    assigned_classroom=room_assignments.get(item["inventory_code"]),
                    **item,
                )
                created_gadgets += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {created_rooms} classroom(s) and {created_gadgets} university gadget(s)."
            )
        )
