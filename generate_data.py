import autosar
import json

# ─────────────────────────────────────────
# V1: 변경 전 - uint8 타입, 0~100도
# ─────────────────────────────────────────
ws1 = autosar.workspace(version='4.2.2')

# DataTypes 패키지 (DataConstraint 서브패키지 필수)
pkg1 = ws1.createPackage('DataTypes', role='DataType')
pkg1.createSubPackage('DataConstrs', role='DataConstraint')
pkg1.createSubPackage('CompuMethods', role='CompuMethod')
basetypes1 = pkg1.createSubPackage('BaseTypes')
basetypes1.createSwBaseType('uint8', 8, nativeDeclaration='uint8')
implTypes1 = pkg1.createSubPackage('ImplementationTypes')
implTypes1.createImplementationDataType(
    'uint8',
    lowerLimit=0, upperLimit=100,
    baseTypeRef='/DataTypes/BaseTypes/uint8',
    typeEmitter='Platform_Type'
)

# PortInterfaces 패키지
portpkg1 = ws1.createPackage('PortInterfaces', role='PortInterface')
portpkg1.createSenderReceiverInterface(
    'TempSensor_IF',
    dataElements=[autosar.DataElement('Temperature', '/DataTypes/ImplementationTypes/uint8')]
)

# SWC 패키지
comppkg1 = ws1.createPackage('ComponentTypes', role='ComponentType')
swc1 = comppkg1.createApplicationSoftwareComponent('CoolingCtrl')
swc1.createRequirePort('TempSensor_In', '/PortInterfaces/TempSensor_IF')

ws1.saveXML('data/cooling_ctrl_v1.arxml', filters=['/DataTypes', '/PortInterfaces', '/ComponentTypes'])
print("✅ v1 생성 완료: uint8, 0~100도")


# ─────────────────────────────────────────
# V2: 변경 후 - float32 타입, -40~200도
# ─────────────────────────────────────────
ws2 = autosar.workspace(version='4.2.2')

pkg2 = ws2.createPackage('DataTypes', role='DataType')
pkg2.createSubPackage('DataConstrs', role='DataConstraint')
pkg2.createSubPackage('CompuMethods', role='CompuMethod')
basetypes2 = pkg2.createSubPackage('BaseTypes')
basetypes2.createSwBaseType('float32', 32, encoding='IEEE754')
implTypes2 = pkg2.createSubPackage('ImplementationTypes')
implTypes2.createImplementationDataType(
    'float32',
    lowerLimit='-INF', upperLimit='INF',
    lowerLimitType='OPEN', upperLimitType='OPEN',
    baseTypeRef='/DataTypes/BaseTypes/float32',
    typeEmitter='Platform_Type'
)

portpkg2 = ws2.createPackage('PortInterfaces', role='PortInterface')
portpkg2.createSenderReceiverInterface(
    'TempSensor_IF_Extended',
    dataElements=[autosar.DataElement('Temperature', '/DataTypes/ImplementationTypes/float32')]
)

comppkg2 = ws2.createPackage('ComponentTypes', role='ComponentType')
swc2 = comppkg2.createApplicationSoftwareComponent('CoolingCtrl')
swc2.createRequirePort('TempSensor_In_Extended', '/PortInterfaces/TempSensor_IF_Extended')

ws2.saveXML('data/cooling_ctrl_v2.arxml', filters=['/DataTypes', '/PortInterfaces', '/ComponentTypes'])
print("✅ v2 생성 완료: float32, -40~200도")


# ─────────────────────────────────────────
# BOM JSON 생성
# ─────────────────────────────────────────
bom = {
    "ECU_CoolingCtrl": {
        "description": "배터리 냉각 제어 ECU",
        "connected_hw": [
            {
                "part_id": "HW-001",
                "name": "Temperature_Sensor_NTC",
                "spec": "측정범위 0~100도, uint8 인터페이스",
                "risk": "포트 타입 변경 시 교체 필요"
            },
            {
                "part_id": "HW-002",
                "name": "Cooling_Fan_Module",
                "spec": "PWM 제어, 냉각 효율 의존",
                "risk": "냉각 알고리즘 변경 시 재검증 필요"
            },
            {
                "part_id": "HW-003",
                "name": "Battery_Thermal_Plate",
                "spec": "알루미늄 소재, 열전도율 기준값 있음",
                "risk": "소재 변경 시 열관리 재시뮬레이션 필요"
            }
        ],
        "upstream": "Battery_Management_System",
        "downstream": "Vehicle_Thermal_Network"
    }
}

with open("data/bom_structure.json", "w", encoding="utf-8") as f:
    json.dump(bom, f, ensure_ascii=False, indent=2)
print("✅ BOM JSON 생성 완료")