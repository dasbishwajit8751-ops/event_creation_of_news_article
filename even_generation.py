import pandas as pd
import re
from typing import Dict, List, Tuple
import json

class SmartEventCreator:
    def __init__(self, csv_file_path: str):
        """Initialize with CSV file"""
        self.df = pd.read_csv(csv_file_path)
        self.events = []
        
        # Define event categories and their patterns
        self.categories = {
            'CRIME_VIOLENCE': {
                'patterns': [
                    r'killed', r'murder', r'shot', r'stabbed', r'attack', r'clash', 
                    r'fight', r'violence', r'gang', r'terrorist', r'drug', r'pistol',
                    r'robbery', r'theft', r'loot', r'extortion', r'arrested', r'jailed'
                ],
                'prefix': 'CRIME:'
            },
            'ACCIDENT_DISASTER': {
                'patterns': [
                    r'accident', r'crash', r'collision', r'drowned', r'fire', r'explosion',
                    r'flood', r'cyclone', r'earthquake', r'lightning', r'storm', r'burn'
                ],
                'prefix': 'DISASTER:'
            },
            'POLITICS_GOVERNMENT': {
                'patterns': [
                    r'election', r'vote', r'poll', r'protest', r'rally', r'demonstration',
                    r'meeting', r'conference', r'summit', r'budget', r'tax', r'policy',
                    r'government', r'minister', r'prime minister', r'president', r'party'
                ],
                'prefix': 'POLITICS:'
            },
            'HEALTH_MEDICAL': {
                'patterns': [
                    r'measles', r'vaccination', r'disease', r'outbreak', r'hospital',
                    r'patient', r'doctor', r'death.*child', r'infected', r'treatment'
                ],
                'prefix': 'HEALTH:'
            },
            'LEGAL_COURT': {
                'patterns': [
                    r'court', r'judge', r'case', r'tribunal', r'verdict', r'sentence',
                    r'bail', r'accused', r'charge sheet', r'hearing', r'convicted'
                ],
                'prefix': 'LEGAL:'
            },
            'BUSINESS_ECONOMY': {
                'patterns': [
                    r'budget', r'tax', r'loan', r'bank', r'company', r'business',
                    r'finance', r'economy', r'trade', r'agreement', r'mou', r'investment'
                ],
                'prefix': 'BUSINESS:'
            },
            'EDUCATION': {
                'patterns': [
                    r'school', r'college', r'university', r'exam', r'student', r'teacher',
                    r'vice-chancellor', r'admission', r'scholarship', r'education'
                ],
                'prefix': 'EDUCATION:'
            },
            'SPORTS': {
                'patterns': [
                    r'football', r'cricket', r'match', r'team', r'player', r'coach',
                    r'tournament', r'world cup', r'final', r'goal', r'win', r'victory'
                ],
                'prefix': 'SPORTS:'
            },
            'ENTERTAINMENT': {
                'patterns': [
                    r'actress', r'actor', r'film', r'movie', r'cannes', r'festival',
                    r'music', r'song', r'drama', r'celebrity', r'hollywood', r'bollywood'
                ],
                'prefix': 'ENTERTAINMENT:'
            },
            'INTERNATIONAL': {
                'patterns': [
                    r'china', r'usa', r'us', r'uk', r'russia', r'india', r'israel',
                    r'iran', r'palestine', r'pakistan', r'american', r'europe'
                ],
                'prefix': 'WORLD:'
            },
            'RELIGION_CULTURE': {
                'patterns': [
                    r'eid', r'hajj', r'ramadan', r'mosque', r'prayer', r'islam',
                    r'rabindranath', r'tagore', r'cultural', r'heritage', r'traditional'
                ],
                'prefix': 'CULTURE:'
            },
            'ENVIRONMENT': {
                'patterns': [
                    r'river', r'forest', r'pollution', r'air quality', r'climate',
                    r'solar', r'renewable', r'energy', r'water', r'padma', r'sundarbans'
                ],
                'prefix': 'ENVIRONMENT:'
            },
            'TECHNOLOGY': {
                'patterns': [
                    r'smartphone', r'google', r'apple', r'iphone', r'android', r'app',
                    r'technology', r'digital', r'online', r'internet', r'social media'
                ],
                'prefix': 'TECH:'
            }
        }
    
    def detect_category(self, summary: str) -> Tuple[str, str]:
        """Detect the category of the news article"""
        if pd.isna(summary):
            return 'GENERAL', ''
        
        summary_lower = str(summary).lower()
        
        # Count matches for each category
        category_scores = {}
        
        for category, info in self.categories.items():
            score = 0
            for pattern in info['patterns']:
                if re.search(pattern, summary_lower):
                    score += 1
            if score > 0:
                category_scores[category] = score
        
        # Get the best matching category
        if category_scores:
            best_category = max(category_scores, key=category_scores.get)
            return best_category, self.categories[best_category]['prefix']
        
        return 'GENERAL', ''
    
    def extract_main_subject(self, summary: str, category: str) -> str:
        """Extract the main subject/person/entity from the summary"""
        if pd.isna(summary):
            return "News"
        
        summary_lower = str(summary).lower()
        original_summary = str(summary)
        
        # Common patterns for different categories
        if category == 'CRIME_VIOLENCE':
            patterns = [
                r'arrested\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'killed\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:youth|man|woman|teenager|child)\s+(?:arrested|killed)'
            ]
        elif category == 'ACCIDENT_DISASTER':
            patterns = [
                r'(?:bus|truck|car|train)\s+(?:accident|crash)',
                r'in\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:area|upazila)',
                r'(?:gas|fire|explosion)\s+(?:leak|blast)'
            ]
        elif category == 'POLITICS_GOVERNMENT':
            patterns = [
                r'(?:minister|advisor|leader)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:election|vote)\s+(?:in\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:protest|rally)\s+(?:by\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)'
            ]
        elif category == 'HEALTH_MEDICAL':
            patterns = [
                r'(?:child|children|baby)\s+(?:died|death)',
                r'(?:measles|disease)\s+(?:outbreak|death)',
                r'(?:hospital|treatment)\s+(?:of\s+)?([A-Z][a-z]+)'
            ]
        elif category == 'SPORTS':
            patterns = [
                r'(?:player|cricketer|footballer)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:team|club)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:final|match)\s+(?:between\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)'
            ]
        elif category == 'BUSINESS_ECONOMY':
            patterns = [
                r'(?:budget|tax)\s+(?:of\s+)?([\d\s]+crore)',
                r'(?:bank|company)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                r'(?:agreement|deal)\s+(?:between|with)\s+([A-Z][a-z]+)'
            ]
        else:
            patterns = [
                r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})'
            ]
        
        # Try to extract entities
        for pattern in patterns:
            matches = re.findall(pattern, original_summary)
            if matches:
                entity = matches[0]
                if isinstance(entity, tuple):
                    entity = entity[0]
                if len(str(entity)) > 3 and len(str(entity)) < 50:
                    return str(entity).strip()
        
        # Extract location if no other entity found
        location_match = re.search(r'in\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:upazila|district)', original_summary)
        if location_match:
            return location_match.group(1)
        
        # Extract first few important words
        words = original_summary.split()
        important_words = [w for w in words if len(w) > 3 and w[0].isupper()]
        if important_words:
            return important_words[0]
        
        return "Incident"
    
    def extract_action(self, summary: str, category: str) -> str:
        """Extract the main action from the summary"""
        if pd.isna(summary):
            return "News"
        
        summary_lower = str(summary).lower()
        
        action_map = {
            'CRIME_VIOLENCE': [
                ('killed', 'Killed'), ('murdered', 'Murdered'), ('arrested', 'Arrested'),
                ('shot', 'Shot'), ('attacked', 'Attacked'), ('clashed', 'Clash'),
                ('drug', 'Drug Bust'), ('robbery', 'Robbery')
            ],
            'ACCIDENT_DISASTER': [
                ('died', 'Dies'), ('killed', 'Killed'), ('accident', 'Accident'),
                ('crash', 'Crash'), ('fire', 'Fire'), ('explosion', 'Explosion'),
                ('drowned', 'Drowns'), ('flood', 'Flood')
            ],
            'POLITICS_GOVERNMENT': [
                ('election', 'Election'), ('protest', 'Protest'), ('meeting', 'Meeting'),
                ('rally', 'Rally'), ('budget', 'Budget'), ('approved', 'Approved'),
                ('launch', 'Launch'), ('announce', 'Announcement')
            ],
            'HEALTH_MEDICAL': [
                ('died', 'Death'), ('outbreak', 'Outbreak'), ('vaccination', 'Vaccination'),
                ('infected', 'Infected'), ('treatment', 'Treatment')
            ],
            'LEGAL_COURT': [
                ('verdict', 'Verdict'), ('sentenced', 'Sentenced'), ('bail', 'Bail Granted'),
                ('arrested', 'Arrested'), ('case', 'Case Filed'), ('hearing', 'Hearing')
            ],
            'BUSINESS_ECONOMY': [
                ('approved', 'Approved'), ('launch', 'Launches'), ('sign', 'Signs'),
                ('agreement', 'Agreement'), ('budget', 'Budget')
            ],
            'SPORTS': [
                ('won', 'Wins'), ('defeated', 'Defeats'), ('match', 'Match'),
                ('final', 'Final'), ('title', 'Title Win'), ('selected', 'Selected')
            ],
            'ENTERTAINMENT': [
                ('release', 'Release'), ('premiere', 'Premiere'), ('award', 'Awarded'),
                ('festival', 'Festival'), ('film', 'Film')
            ]
        }
        
        # Get actions for the category
        actions = action_map.get(category, [])
        
        # Find matching action
        for keyword, action in actions:
            if keyword in summary_lower:
                return action
        
        # Default actions based on category
        default_actions = {
            'CRIME_VIOLENCE': 'Incident',
            'ACCIDENT_DISASTER': 'Accident',
            'POLITICS_GOVERNMENT': 'Event',
            'HEALTH_MEDICAL': 'Outbreak',
            'LEGAL_COURT': 'Legal Case',
            'BUSINESS_ECONOMY': 'Business',
            'SPORTS': 'Match',
            'ENTERTAINMENT': 'Event',
            'INTERNATIONAL': 'Crisis',
            'RELIGION_CULTURE': 'Celebration',
            'ENVIRONMENT': 'Issue',
            'TECHNOLOGY': 'Launch',
            'GENERAL': 'News'
        }
        
        return default_actions.get(category, 'News')
    
    def create_event_name(self, summary: str) -> Dict:
        """Create a meaningful 3-4 word event name"""
        if pd.isna(summary) or summary == "":
            return {'event_name': 'General News', 'category': 'GENERAL', 'category_prefix': ''}
        
        summary_str = str(summary)
        
        # Detect category
        category, category_prefix = self.detect_category(summary_str)
        
        # Extract main subject/entity
        subject = self.extract_main_subject(summary_str, category)
        
        # Extract action
        action = self.extract_action(summary_str, category)
        
        # Build event name (3-4 words)
        if len(subject.split()) == 1:
            event_name = f"{action} {subject}"
        elif len(subject.split()) == 2:
            event_name = f"{action} {subject}"
        else:
            # Take first 2 words of subject
            subject_short = ' '.join(subject.split()[:2])
            event_name = f"{action} {subject_short}"
        
        # Ensure 3-4 words
        name_parts = event_name.split()
        if len(name_parts) < 3:
            if category == 'CRIME_VIOLENCE' and 'Arrest' in action:
                event_name = f"Police Arrest {subject}"
            elif category == 'ACCIDENT_DISASTER':
                event_name = f"Fatal {action} {subject}"
            elif category == 'POLITICS_GOVERNMENT':
                event_name = f"Government {action} {subject}"
            elif category == 'HEALTH_MEDICAL':
                event_name = f"Health {action} {subject}"
            else:
                prefix_clean = category_prefix.replace(':', '')
                if prefix_clean:
                    event_name = f"{prefix_clean} {action} {subject}"
                else:
                    event_name = f"{action} {subject} News"
        
        # Clean and format
        event_name = re.sub(r'\s+', ' ', event_name)
        event_name = event_name.strip()
        
        # Capitalize properly
        event_name = ' '.join([w.capitalize() for w in event_name.split()])
        
        # Ensure max 4 words
        if len(event_name.split()) > 4:
            event_name = ' '.join(event_name.split()[:4])
        
        # Remove any empty or weird characters
        event_name = re.sub(r'[^\w\s]', '', event_name)
        
        return {
            'event_name': event_name if len(event_name) > 3 else 'News Event',
            'category': category,
            'category_prefix': category_prefix
        }
    
    def generate_events(self) -> pd.DataFrame:
        """Generate events for all articles"""
        events_data = []
        
        print(f"📊 Processing {len(self.df)} articles...")
        
        for idx, row in self.df.iterrows():
            summary = row['summary'] if not pd.isna(row['summary']) else ""
            
            if not summary:
                event_info = {'event_name': 'No Summary', 'category': 'GENERAL', 'category_prefix': ''}
            else:
                event_info = self.create_event_name(summary)
            
            events_data.append({
                'article_no': row['article_no'],
                'event_name': event_info['event_name'],
                'category': event_info['category'],
                'headline': row['headline_english'] if not pd.isna(row['headline_english']) else '',
                'summary_preview': str(summary)[:150] + "..." if len(str(summary)) > 150 else str(summary),
                'published_date': row['published_date'] if not pd.isna(row['published_date']) else ''
            })
        
        self.events_df = pd.DataFrame(events_data)
        return self.events_df
    
    def print_detailed_summary(self):
        """Print detailed summary of generated events"""
        if not hasattr(self, 'events_df'):
            self.generate_events()
        
        print("\n" + "="*90)
        print("📰 EVENT GENERATION REPORT".center(90))
        print("="*90)
        print(f"📊 Total Articles Processed: {len(self.events_df)}")
        print(f"📁 Unique Events Created: {self.events_df['event_name'].nunique()}")
        print(f"🏷️  Categories: {len([c for c in self.categories.keys()])}")
        print("="*90)
        
        # Show events by category
        print("\n📂 EVENTS BY CATEGORY:")
        print("-"*90)
        
        category_stats = self.events_df['category'].value_counts()
        
        for category, count in category_stats.head(10).items():
            print(f"\n🔹 {category} ({count} articles)")
            category_events = self.events_df[self.events_df['category'] == category]
            
            # Show top 5 events in this category
            top_events = category_events['event_name'].value_counts().head(5)
            for event, freq in top_events.items():
                print(f"   • {event} - {freq} article{'s' if freq > 1 else ''}")
        
        print("\n" + "="*90)
        print("📋 SAMPLE EVENTS (First 20 articles):")
        print("-"*90)
        
        for idx, row in self.events_df.head(20).iterrows():
            print(f"\n{idx+1}. [{row['category']}] {row['event_name']}")
            headline = str(row['headline'])
            if len(headline) > 70:
                print(f"   📰 {headline[:70]}...")
            else:
                print(f"   📰 {headline}")
        
        print("\n" + "="*90)
    
    def save_outputs(self):
        """Save generated events to multiple files"""
        if not hasattr(self, 'events_df'):
            self.generate_events()
        
        # Save full events list
        self.events_df.to_csv('article_events.csv', index=False, encoding='utf-8')
        print("✅ Saved: article_events.csv")
        
        # Save unique events with counts
        unique_events = self.events_df.groupby(['event_name', 'category']).size().reset_index(name='article_count')
        unique_events = unique_events.sort_values('article_count', ascending=False)
        unique_events.to_csv('unique_events_by_category.csv', index=False, encoding='utf-8')
        print("✅ Saved: unique_events_by_category.csv")
        
        # Save JSON for developers
        output_json = []
        for _, row in self.events_df.iterrows():
            output_json.append({
                'article_no': row['article_no'],
                'event_name': row['event_name'],
                'category': row['category'],
                'headline': row['headline']
            })
        
        with open('events_output.json', 'w', encoding='utf-8') as f:
            json.dump(output_json, f, indent=2, ensure_ascii=False)
        print("✅ Saved: events_output.json")
        
        # Category-wise summary
        category_summary = self.events_df.groupby(['category', 'event_name']).size().reset_index(name='count')
        category_summary = category_summary.sort_values(['category', 'count'], ascending=[True, False])
        category_summary.to_csv('category_wise_events.csv', index=False, encoding='utf-8')
        print("✅ Saved: category_wise_events.csv")

def main():
    # Load your CSV file
    csv_file = "summarized_articles.csv"
    
    print("🚀 Smart Event Creator Starting...")
    print("="*60)
    
    # Create event creator
    creator = SmartEventCreator(csv_file)
    
    # Generate events
    creator.generate_events()
    
    # Print detailed summary
    creator.print_detailed_summary()
    
    # Save all outputs
    print("\n💾 Saving output files...")
    creator.save_outputs()
    
    print("\n✅ Done! Check the generated CSV files for results.")

if __name__ == "__main__":
    main()