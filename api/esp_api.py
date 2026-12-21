from imports import json, APIRouter
from api.validation import parse_readings

def create_esp_router(update_temperature):
    router = APIRouter(prefix='/api')

    @router.post('/readings')
    async def receive_readings(payload:dict):

        try:
            timestamp, readings = parse_readings(payload)
        except ValueError as error:
            return {'ack': False, 'error': str(error)}

        updated = 0
        # Update the card item
        for sensor_name, temperature in readings:
            if update_temperature(sensor_name, temperature):
                updated += 1
        
        return {
            'ack': True,
            'status': 'validated',
            'timestamp': timestamp,
            'readings': readings,
            'count': updated
        }

    return router

def process_readings(payload:dict):
    print('\n========== ESP32 READING ==========')
    print(json.dumps(payload, indent=4, default=str))
    print('===================================\n', flush=True)
    