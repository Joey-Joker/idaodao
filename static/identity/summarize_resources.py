from pathlib import Path
import json,re,xml.etree.ElementTree as ET,hashlib,collections
H=Path(__file__).resolve().parent
D=json.loads((H/'resource_inventory.json').read_text(encoding='utf8'))
def table(tag):
 result=[]
 for s in D['objects']:
  if not s['parsed']:continue
  if tag not in (H/s['file']).read_text(encoding='utf8')[:350]:continue
  result.append({k:s[k] for k in ('object_name','file','offset','sha256','record_counts','fields')})
 return result
families={
 'identity':['JHCareerTable','IdentityCfgTable','IdentityLevelTable','IdentityTalentTable','IdentityAttrTable','IdentityExpTable','IdentityCostTable','IdentityResetCfgTable','IdentityDailyQuestTable','IdentityDailyQuestTypeTable'],
 'practice':['PracticePlayTable','PracticeLevelTable','PracticeCommTable','GrowthIdentityTable','JianghuPlayClientTable'],
 'cooking':['CookBookTable','CookMaterialTable','CookingMapTable','CookPracticeDecoCfgTable','CookMingYuBoxTable'],
 'fishing':['FishTable','FishGroupTable','FishGroupRefreshTable','FishingBiteTable','FishBasicTable','FishEquipTable','FishPriceTable','FishAppearInfoTable','FishAtlasTable','FishRaceTable','FishRaceScoreTable','FishRaceRewardTable'],
 'escort':['DartDeliveryCfgTable','DartDeliveryPublishTable','DartCarPathNodeTable','DartDeliveryGlobalTable','DartDeliverySupportTable','DartDeliveryCashDartUpgradeTable','DartDeliveryManorCfgTable','DartDeliveryIdcCrossDartTable'],
 'arrest':['ArrestEntryCfgTable','ArrestCfgTable','ArrestMapTable','ArrestPlaneIDTable','ArrestPlaneTable','ArrestPlanePathTable','ArrestPlayTable','ArrestRandomTable','ArrestRequestTable','ArrestFriendlyNPCTable','ArrestEnemyNPCTable','ArrestBuffTable','ArrestBaseRewardTable','ArrestEstimateRewardTable'],
 'assassination':['PveAssassinationPublishTable','PveAssassinationTable'],
 'hunt_capture':['AnimalTable','AnimalTrapTable','HuntingDamageEffectTable','HuntingGroundCfgTable','HuntingGroundActivityCfgTable'],
 'treasure':['TreasureCfgTable','TreasureRegionCfgTable','TreasureSpawnCfgTable','TreasureRewardTable','GroupTreasureCfgTable','GroupTreasureSpawnCfgTable','OwnTeamTreasureRewardTable','DailyTeamTreasureTable','TreasureMapInfoTable','TreasureMapEventTable','TreasureMapPlaneTable','GeneralTreasureTable'],
 'scholar_musician':['AtlasCfgTable','MusicTable','CMusicConfigTable','PoemPanelConfig','QuizIdentityTable'],
 'manufacture':['CraftRecipeTable','CraftSkillTable','CraftRecipeNameTable','ManufactureLevelTable','ManufactureCfgTable','FoundryIdentityTable'],
 'vitality':['VitalityRestoreCfgTable']}
operations={
 'cooking':{'chain':['material inventory slot -> CookMaterial practice/talent gate -> four material selection -> COOK_REQ recipe_id0 for first discovery or unlocked recipeID -> original CookBook normal/critical output -> absolute recipe PROF_SYNC and book INFO_RSP'], 'fields':['iCostVitality','iSuiyinCost','iProductId','iProductNum','iCriticalProductId','iCriticalProductNum'], 'missing':['original server recipe-prof award','critical probability composition','all replacement/any-material matcher and tie policy'], 'implementation':'identity_cooking.py explicitly distinguishes original candidate quote from offline-original-cost-cook-progress-v1 reconstruction'},
 'gathering':{'chain':['CookingMap map/radius/material list display -> CookMaterial source description and iSttID -> actual designer collection object/skill validation -> material grant'], 'missing':['CookingMap is a large map tooltip region, not exact interactable spawn; resource stock/actual gather events must be joined by original map/definition; do not spawn one material at each tooltip center']},
 'fishing':{'chain':['FishAppearInfo map/time/region -> FishGroupRefresh map+regions+refresh/count+bait -> FishGroup fish IDs and weights -> FishingBite time/bite table -> Fish per fish force/pull/time/success-failure vitality -> item nItemId -> FishPrice/explicit event rewards'], 'missing':['actual water-region geometry and client fishing state/packet protocol','resolve precedence between FishBasic global150/90 vitality and per-fish100/50 fields; do not sum both by name','native random selection semantics and daily counts']},
 'escort':{'chain':['DartDeliveryPublish Map_id/Npc_id/Path_id/Dart_id -> DartDeliveryCfg mDeliveryMap+Npc+path record -> mDartInfo level/member/cost/cargo -> DartCarPathNode positions -> destination region -> original completion reward'], 'missing':['server convoy movement/escort identity ownership and mission scripts','map NPC InstanceID vs template ID join','server loot/raid branch and shared reward calculation']},
 'arrest':{'chain':['ArrestEntry level segment -> ArrestMap connected map/service NPC -> PlaneID/Plane/PlanePath -> Play type/event ID -> original Request condition -> Friend/Enemy NPC config -> evaluation reward rows'], 'missing':['original plane script event lifecycle and guards','server rating composition and drop execution']},
 'assassination':{'chain':['Publish level group TaskPacks chance/TaskInfos ID -> PveAssassination Task ID -> task Map_id + NpcInfos Map_id/Instance_id/Owner_cfg_id -> level segment Fee/Need_item_id/num -> original target completion -> Reward/BindReward/items/mail'], 'missing':['join Instance_id to map designer placement, not NPC template ID','publish assignment RNG/ownership/claim idempotency','PVP player murder cannot be recreated as targeting arbitrary service NPC']},
 'hunt_capture':{'chain':['Animal original dwAnimalID -> bCanBeShot/bCanBeTrapped and shoot level -> original NPC placement -> HuntingDamageEffect power band or AnimalTrap range/time/capture-rate -> nDropId/nPetId/nPetCageId'], 'missing':['some Animal IDs are disabled shooting/capture or designer-triggered; do not spawn all166 automatically','map placement, drop-table exact interpretation, tame/pet lifecycle']},
 'treasure':{'chain':['TreasureCfg original scan/dig spell900403/item2100123 -> map/region spawn group -> range checks iDigDistance1500 -> TreasureReward by map/skill/player level -> original weighted DROP or NPC result -> group restrictions and settlement'], 'missing':['region group geometry and weighted draw policy','drop IDs/NPC results require exact other catalogs','daily state limits and team ownership']},
 'scholar_musician':{'chain':['AtlasCfg map/regions/weather/time/quest conditions -> cost items+scheduling/skill -> recipe and painting product -> collection rewards','MusicTable original17 pieces instrument counts/syllables/animations/music/buff/CD/Quyi cost -> player performance lifecycle -> original Rhythm_buff'], 'missing':['server performance acceptance/timing/grouping rules','symbolic atlas item IDs must join item enum; not numeric strings by accident','CMusic has legacy/test descriptions and is not automatically active gameplay evidence']}}
result={'schema':'original-identity-resource-chains-v1','inventory':'resource_inventory.json','families':{k:{t:table(t) for t in tags} for k,tags in families.items()},'operations':operations,
 'cautions':['Raw table resource existence is not proof of runtime enabled feature or complete server behavior.','Many original objects are anonymous ObjName=None; GameObj mFullName and root table tags identify split rows.','Actual child rows are counted; original ArrayCount attributes are often1 despite many data rows.','No production, save, live process or observer changes in this audit.']}
(H/'resource_chains.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('families',len(families),'operations',len(operations))
